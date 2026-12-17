"""
Live Weather Tool using the Open-Meteo API (free, no API key required).
Extracts the destination city from user messages and fetches real-time
current weather + 5-day forecast data for IBM Granite.
"""

import re
import time
import logging
from typing import Optional
import requests

logger = logging.getLogger(__name__)

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
REQUEST_TIMEOUT = 8
CACHE_TTL_SECONDS = 600  # 10 minutes

# Famous tourist states/regions or ambiguous names where city-only geocoding can pick the wrong place
_KNOWN_DESTINATIONS: dict[str, tuple[str, float, float]] = {
    "goa": ("Goa, India", 15.4909, 73.8278),
    "manali": ("Manali, Himachal Pradesh, India", 32.2432, 77.1892),
    "kerala": ("Kerala (Kochi), India", 9.9312, 76.2673),
    "kashmir": ("Kashmir (Srinagar), India", 34.0837, 74.7973),
    "ladakh": ("Ladakh (Leh), India", 34.1526, 77.5771),
    "sikkim": ("Sikkim (Gangtok), India", 27.3314, 88.6138),
    "andaman": ("Andaman (Port Blair), India", 11.6234, 92.7265),
}

# Simple in-memory TTL cache keyed by lowercase destination name
_WEATHER_CACHE: dict[str, tuple[float, Optional[dict]]] = {}

# WMO Weather interpretation codes (Open-Meteo standard)
WMO_CODES = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Foggy",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    56: "Light freezing drizzle",
    57: "Dense freezing drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snowfall",
    73: "Moderate snowfall",
    75: "Heavy snowfall",
    77: "Snow grains",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}

# Trailing phrases that frequently follow a destination name in natural language
_TRAILING_CLAUSE_RE = re.compile(
    r"\s+(?:in|on|for|with|under|below|around|from|by|this|next|during|at|of|to|and|,)\b.*$",
    re.IGNORECASE,
)

# Non-destination words that should never be treated as city names
_NON_PLACE_WORDS = {
    "a", "an", "the", "my", "our", "me", "budget", "trip", "tour", "travel",
    "vacation", "holiday", "honeymoon", "adventure", "weekend", "week",
    "days", "day", "night", "nights", "people", "person", "friends", "family",
    "couple", "solo", "packing", "checklist", "weather", "hotel", "hotels",
    "food", "tips", "itinerary", "plan", "someone", "somewhere", "anywhere",
    "january", "february", "march", "april", "may", "june", "july", "august",
    "september", "october", "november", "december", "summer", "winter", "monsoon",
}

# Explicit destination patterns (ordered from most specific to least specific)
_DEST_PATTERNS = [
    re.compile(r"\bdestination\s*[:=-]\s*([A-Za-z][A-Za-z\s.'-]{1,40})", re.IGNORECASE),
    re.compile(r"\bfrom\s+[A-Za-z\s.'-]{2,30}?\s+to\s+([A-Za-z][A-Za-z\s.'-]{1,40})", re.IGNORECASE),
    re.compile(
        r"\b(?:visit|visiting|explore|exploring|tour|touring|destination)\s+(?:to\s+)?([A-Za-z][A-Za-z\s.'-]{1,40})",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:trip|travel|traveling|travelling|go|going|fly|flying|head|heading|vacation|holiday|honeymoon|getaway)\s+to\s+([A-Za-z][A-Za-z\s.'-]{1,40})",
        re.IGNORECASE,
    ),
    re.compile(r"\bto\s+([A-Za-z][A-Za-z\s.'-]{1,40})", re.IGNORECASE),
]


def _clean_candidate(raw: str) -> Optional[str]:
    """Trim trailing modifiers/punctuation and validate that a candidate looks like a place name."""
    cleaned = _TRAILING_CLAUSE_RE.sub("", raw).strip(" .,:;!?\"'()[]{}")
    cleaned = re.sub(r"\s+", " ", cleaned)
    if not cleaned or len(cleaned) < 2 or len(cleaned) > 40:
        return None
    if any(ch.isdigit() for ch in cleaned):
        return None

    words = cleaned.lower().split()
    if len(words) > 4 or all(w in _NON_PLACE_WORDS for w in words):
        return None
    if words[0] in _NON_PLACE_WORDS:
        return None

    return cleaned.title()


def extract_destination_from_text(text: str, assistant_asked_destination: bool = False) -> Optional[str]:
    """Extract a destination city/country from a single user message."""
    if not text or not text.strip():
        return None

    text_no_source = re.sub(r"\bfrom\s+[A-Za-z\s.'-]{2,30}(?=\s+(?:for|with|under|in|on)\b|$)", "", text, flags=re.IGNORECASE)

    for pattern in _DEST_PATTERNS:
        for match in pattern.finditer(text):
            candidate = _clean_candidate(match.group(1))
            if candidate:
                return candidate

    if assistant_asked_destination:
        stripped = text_no_source.strip(" .,:;!?")
        if 2 <= len(stripped) <= 35 and len(stripped.split()) <= 3:
            candidate = _clean_candidate(stripped)
            if candidate:
                return candidate

    return None


def extract_destination(
    current_message: str,
    conversation_history: Optional[list] = None,
    saved_destination: Optional[str] = None,
) -> Optional[str]:
    """
    Determine the active destination for the conversation.
    Checks the latest user message first, then falls back to saved session state
    or earlier turns in conversation_history.
    """
    history = conversation_history or []

    asked_dest = False
    for turn in reversed(history):
        if turn.get("role") == "assistant":
            content = turn.get("content", "").lower()
            asked_dest = any(
                kw in content for kw in ("destination", "where would you like", "which city", "which place", "where are you planning")
            )
            break

    dest = extract_destination_from_text(current_message, assistant_asked_destination=asked_dest)
    if dest:
        return dest

    if saved_destination:
        return saved_destination

    for idx in range(len(history) - 1, -1, -1):
        turn = history[idx]
        if turn.get("role") != "user":
            continue
        prev_asked = False
        if idx > 0 and history[idx - 1].get("role") == "assistant":
            prev_content = history[idx - 1].get("content", "").lower()
            prev_asked = "destination" in prev_content or "where" in prev_content
        dest = extract_destination_from_text(turn.get("content", ""), assistant_asked_destination=prev_asked)
        if dest:
            return dest

    return None


def _describe_wmo_code(code: Optional[int]) -> str:
    if code is None:
        return "Unknown conditions"
    return WMO_CODES.get(int(code), f"Weather code {code}")


def fetch_weather(destination: str) -> Optional[dict]:
    """
    Fetch live current weather and 5-day forecast for `destination` via Open-Meteo.
    Returns None gracefully if the place cannot be geocoded or the API fails.
    """
    if not destination or not destination.strip():
        return None

    cache_key = destination.strip().lower()
    now = time.time()
    cached = _WEATHER_CACHE.get(cache_key)
    if cached and (now - cached[0]) < CACHE_TTL_SECONDS:
        return cached[1]

    try:
        known = _KNOWN_DESTINATIONS.get(cache_key)
        if known:
            location_label, latitude, longitude = known
        else:
            geo_resp = requests.get(
                GEOCODING_URL,
                params={"name": destination.strip(), "count": 5, "language": "en", "format": "json"},
                timeout=REQUEST_TIMEOUT,
            )
            geo_resp.raise_for_status()
            geo_data = geo_resp.json()
            results = geo_data.get("results") or []
            if not results:
                _WEATHER_CACHE[cache_key] = (now, None)
                return None

            target_lower = destination.strip().lower()
            place = max(
                results,
                key=lambda r: (
                    1 if (r.get("name") or "").strip().lower() == target_lower else 0,
                    r.get("population") or 0,
                ),
            )
            city_name = place.get("name", destination.strip())
            country = place.get("country", "")
            location_label = f"{city_name}, {country}".strip(", ")
            latitude = place["latitude"]
            longitude = place["longitude"]

        forecast_resp = requests.get(
            FORECAST_URL,
            params={
                "latitude": latitude,
                "longitude": longitude,
                "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m",
                "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                "forecast_days": 5,
                "timezone": "auto",
            },
            timeout=REQUEST_TIMEOUT,
        )
        forecast_resp.raise_for_status()
        forecast_data = forecast_resp.json()

        current = forecast_data.get("current", {})
        daily = forecast_data.get("daily", {})

        curr_temp = current.get("temperature_2m")
        feels_like = current.get("apparent_temperature")
        humidity = current.get("relative_humidity_2m")
        wind_kmh = current.get("wind_speed_10m")
        curr_condition = _describe_wmo_code(current.get("weather_code"))

        dates = daily.get("time") or []
        codes = daily.get("weather_code") or []
        t_maxs = daily.get("temperature_2m_max") or []
        t_mins = daily.get("temperature_2m_min") or []
        rain_probs = daily.get("precipitation_probability_max") or []

        daily_list = []
        for i, date_str in enumerate(dates):
            daily_list.append({
                "date": date_str,
                "condition": _describe_wmo_code(codes[i] if i < len(codes) else None),
                "temp_min_c": t_mins[i] if i < len(t_mins) else None,
                "temp_max_c": t_maxs[i] if i < len(t_maxs) else None,
                "rain_prob": rain_probs[i] if i < len(rain_probs) else None,
            })

        weather_info = {
            "location": location_label,
            "latitude": latitude,
            "longitude": longitude,
            "current": {
                "temperature_c": curr_temp,
                "feels_like_c": feels_like,
                "humidity": humidity,
                "wind_kmh": wind_kmh,
                "condition": curr_condition,
            },
            "daily": daily_list,
            "summary_badge": (
                f"{location_label}: {round(curr_temp)}°C, {curr_condition}"
                if curr_temp is not None
                else f"{location_label}: {curr_condition}"
            ),
        }
        weather_info["prompt_context"] = format_weather_for_prompt(weather_info)

        _WEATHER_CACHE[cache_key] = (now, weather_info)
        return weather_info

    except requests.RequestException as exc:
        logger.warning("Open-Meteo lookup failed for '%s': %s", destination, exc)
        return None
    except Exception as exc:
        logger.warning("Unexpected error fetching weather for '%s': %s", destination, exc)
        return None


def format_weather_for_prompt(weather_info: dict) -> str:
    """Format fetched Open-Meteo weather data into a compact prompt block for IBM Granite."""
    curr = weather_info["current"]
    lines = [
        f"[LIVE WEATHER DATA FROM OPEN-METEO FOR {weather_info['location'].upper()}]",
        (
            f"Current: {curr['temperature_c']}°C (feels like {curr['feels_like_c']}°C), "
            f"{curr['condition']}, Humidity {curr['humidity']}%, Wind {curr['wind_kmh']} km/h"
        ),
        "5-Day Forecast:",
    ]
    for day in weather_info.get("daily", []):
        rain_part = f", Rain chance {day['rain_prob']}%" if day.get("rain_prob") is not None else ""
        lines.append(
            f"- {day['date']}: {day['condition']}, {day['temp_min_c']}°C to {day['temp_max_c']}°C{rain_part}"
        )
    return "\n".join(lines)
