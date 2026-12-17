"""
AI Travel Planner Agent - Flask Backend
Uses IBM Watsonx + IBM Granite with live Open-Meteo weather and SQLite persistence.
"""

import os
import re
from flask import Flask, render_template, request, jsonify, session, Response
from ibm_watsonx_ai import Credentials
from ibm_watsonx_ai.foundation_models import ModelInference
from ibm_watsonx_ai.metanames import GenTextParamsMetaNames as GenParams
from dotenv import load_dotenv
import uuid

from weather_tool import extract_destination, fetch_weather
import trip_db

# Load environment variables from .env file.
# override=True ensures values are always refreshed from .env on each reload.
load_dotenv(override=True)

# Initialize Flask app
app = Flask(__name__)

# Secret key for session management (cookie now stores only trip_id, not full chat history)
app.secret_key = os.getenv("FLASK_SECRET_KEY") or os.urandom(24)

# Initialize SQLite database for saved trips
trip_db.init_db()


# Cached model instance keyed by (api_key, project_id, watsonx_url)
_MODEL_CACHE: dict[tuple[str, str, str], ModelInference] = {}


def get_watsonx_model():
    """
    Create or reuse an IBM Granite model inference instance.
    Reads credentials fresh from environment on every call so that
    .env changes are picked up without restarting the server.
    """
    # Read credentials inside the function to avoid module-level timing issues
    api_key     = os.getenv("IBM_CLOUD_API_KEY", "").strip()
    project_id  = os.getenv("PROJECT_ID", "").strip()
    watsonx_url = os.getenv("IBM_WATSONX_URL", "https://us-south.ml.cloud.ibm.com").strip()

    # Guard: raise a clear error rather than sending a bad key to IBM
    if not api_key or api_key == "your_ibm_cloud_api_key_here":
        raise ValueError(
            "IBM_CLOUD_API_KEY is missing or still set to the placeholder value. "
            "Open your .env file and paste your real IBM Cloud API key."
        )
    if not project_id or project_id == "your_watsonx_project_id_here":
        raise ValueError(
            "PROJECT_ID is missing or still set to the placeholder value. "
            "Open your .env file and paste your real Watsonx project ID."
        )

    cache_key = (api_key, project_id, watsonx_url)
    if cache_key in _MODEL_CACHE:
        return _MODEL_CACHE[cache_key]

    credentials = Credentials(
        url=watsonx_url,
        api_key=api_key,
    )

    # IBM Granite 4 — latest Granite chat model available on Watsonx Lite
    model = ModelInference(
        model_id="ibm/granite-4-h-small",
        credentials=credentials,
        project_id=project_id,
    )
    _MODEL_CACHE[cache_key] = model

    return model


# ─────────────────────────────────────────────
# System Prompt for the Travel Agent
# ─────────────────────────────────────────────

SYSTEM_PROMPT = """
You are an expert AI Travel Planner.

Generate a complete travel plan whenever the user provides enough information.

Required information:
- Source city
- Destination
- Duration OR travel dates
- Budget
- Number of travellers

Rules:
1. If the required information is already available, DO NOT ask follow-up questions.
2. If travel dates are missing but duration is given, assume the trip starts on the next convenient weekend and mention that this is an assumption.
3. Ask follow-up questions ONLY if destination, source, duration, budget or travellers are missing.
4. Keep the response between 300 and 500 words.
5. Use Indian Rupees (₹) for all prices.
6. Recommend one hotel.
7. Keep responses concise and well formatted.
8. When [LIVE WEATHER DATA FROM OPEN-METEO ...] is provided, use those real temperatures, conditions, and rain chances to tailor your itinerary, packing, and weather advice. Do not invent different live temperatures.

Include only the sections requested by the user.
Do not add extra sections unless the user asks for them.
"""


def build_messages(conversation_history: list, weather_info: dict | None = None) -> list:
    """
    Build the messages list for the Watsonx Chat API.
    Prepends the system prompt (plus live Open-Meteo weather context if available),
    then appends the full conversation history.
    The Chat API (model.chat) is the current standard — generate_text is deprecated.
    """
    system_content = SYSTEM_PROMPT.strip()
    if weather_info and weather_info.get("prompt_context"):
        system_content += "\n\n" + weather_info["prompt_context"]

    # System message always goes first
    messages = [{"role": "system", "content": system_content}]

    # Append every user / assistant turn from the session history
    for turn in conversation_history:
        messages.append({
            "role":    turn.get("role", "user"),
            "content": turn.get("content", ""),
        })

    return messages


# ─────────────────────────────────────────────
# Flask Routes
# ─────────────────────────────────────────────

def _make_trip_title(user_message: str, destination: str | None) -> str:
    """Create a concise readable title for the Saved Trips sidebar."""
    if destination:
        return f"{destination} Trip"
    snippet = re.sub(r"\s+", " ", user_message).strip()
    return snippet[:42] + ("…" if len(snippet) > 42 else "")


@app.route("/")
def index():
    """
    Serve the main chat page.
    Assigns a fresh active trip ID while preserving past trips in SQLite.
    """
    session["trip_id"] = str(uuid.uuid4())
    return render_template("index.html")


@app.route("/chat", methods=["POST"])
def chat():
    """
    Handle incoming chat messages from the frontend.
    Receives user message → loads SQLite trip history → fetches live Open-Meteo weather
    → calls IBM Granite → persists both turns in SQLite → returns AI response.

    Request JSON:  { "message": "user text here", "trip_id": "optional-uuid" }
    Response JSON: { "response": "...", "weather": {...} | null, "trip_id": "...", "trip_title": "..." }
    """
    try:
        # Parse the incoming user message safely
        data         = request.get_json(silent=True) or {}
        user_message = (data.get("message") or "").strip()

        if not user_message:
            return jsonify({"error": "Empty message received."}), 400

        # Resolve active trip_id from payload or lightweight session cookie
        trip_id = (data.get("trip_id") or session.get("trip_id") or str(uuid.uuid4())).strip()
        session["trip_id"] = trip_id

        existing_trip = trip_db.get_trip(trip_id)
        history       = trip_db.get_trip_messages(trip_id)
        saved_dest    = existing_trip["destination"] if existing_trip else None

        # Detect destination city and fetch live Open-Meteo forecast if available
        destination = extract_destination(
            user_message,
            conversation_history=history,
            saved_destination=saved_dest,
        )
        weather_info = fetch_weather(destination) if destination else None

        # Build prompt history for this turn without mutating DB before Watsonx succeeds
        conversation = [{"role": m["role"], "content": m["content"]} for m in history]
        conversation.append({"role": "user", "content": user_message})

        # Build the messages list and call IBM Granite via the Chat API
        model    = get_watsonx_model()
        messages = build_messages(conversation, weather_info=weather_info)
        result   = model.chat(
            messages=messages,
            params={
                GenParams.MAX_NEW_TOKENS:     1024,
                GenParams.TEMPERATURE:        0.7,
                GenParams.TOP_P:              0.9,
                GenParams.REPETITION_PENALTY: 1.1,
            },
        )

        # Extract the assistant's reply from the chat response structure
        ai_response = (
            result["choices"][0]["message"]["content"].strip()
            if result.get("choices") else
            "Sorry, I couldn't generate a response. Please try again."
        )

        # Persist trip metadata + both turns in SQLite
        first_user_msg = history[0]["content"] if history else user_message
        trip_title     = _make_trip_title(first_user_msg, destination or saved_dest)
        trip_db.upsert_trip(trip_id, title=trip_title, destination=destination or saved_dest)

        weather_badge = weather_info["summary_badge"] if weather_info else None
        trip_db.add_message(trip_id, "user", user_message)
        trip_db.add_message(trip_id, "assistant", ai_response, weather_summary=weather_badge)

        weather_payload = None
        if weather_info:
            weather_payload = {
                "location":      weather_info["location"],
                "summary_badge": weather_badge,
                "current":       weather_info["current"],
            }

        return jsonify({
            "response":   ai_response,
            "weather":    weather_payload,
            "trip_id":    trip_id,
            "trip_title": trip_title,
        })

    except Exception as e:
        # Return a user-friendly error message
        error_msg = f"An error occurred while contacting IBM Watsonx: {str(e)}"
        print(f"[ERROR] {error_msg}")
        return jsonify({"error": error_msg}), 500


@app.route("/reset", methods=["POST"])
def reset():
    """
    Start a fresh active trip without deleting saved trips in SQLite.
    Called when the user clicks 'New Trip'.
    """
    new_trip_id = str(uuid.uuid4())
    session["trip_id"] = new_trip_id
    return jsonify({"status": "Conversation reset successfully.", "trip_id": new_trip_id})


@app.route("/trips", methods=["GET"])
def list_saved_trips():
    """Return all saved trips from SQLite for the sidebar history list."""
    return jsonify({
        "trips":          trip_db.list_trips(),
        "active_trip_id": session.get("trip_id"),
    })


@app.route("/trips/<trip_id>", methods=["GET"])
def get_saved_trip(trip_id: str):
    """Load a saved trip's messages from SQLite and set it as the active trip."""
    trip = trip_db.get_trip(trip_id)
    if not trip:
        return jsonify({"error": "Trip not found."}), 404

    session["trip_id"] = trip_id
    messages = trip_db.get_trip_messages(trip_id)
    return jsonify({"trip": trip, "messages": messages})


@app.route("/trips/<trip_id>", methods=["DELETE"])
def delete_saved_trip(trip_id: str):
    """Delete a saved trip from SQLite."""
    deleted = trip_db.delete_trip(trip_id)
    if not deleted:
        return jsonify({"error": "Trip not found."}), 404

    if session.get("trip_id") == trip_id:
        session["trip_id"] = str(uuid.uuid4())

    return jsonify({"status": "Trip deleted.", "active_trip_id": session.get("trip_id")})


@app.route("/trips/<trip_id>/download", methods=["GET"])
def download_trip(trip_id: str):
    """Download the saved trip itinerary/conversation as a clean Markdown file."""
    trip = trip_db.get_trip(trip_id)
    if not trip:
        return jsonify({"error": "Trip not found."}), 404

    messages = trip_db.get_trip_messages(trip_id)
    lines = [
        f"# {trip['title']}",
        f"_Generated with AI Travel Planner (IBM Granite + Open-Meteo)_",
        f"_Last updated: {trip['updated_at']}_",
        "",
        "---",
        "",
    ]

    for msg in messages:
        if msg["role"] == "user":
            lines.append(f"### You\n{msg['content']}\n")
        else:
            lines.append("### AI Travel Planner")
            if msg.get("weather_summary"):
                lines.append(f"> **Live Weather:** {msg['weather_summary']}\n")
            lines.append(f"{msg['content']}\n")
            lines.append("---\n")

    safe_slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", trip["title"]).strip("_").lower() or "travel_plan"
    markdown_body = "\n".join(lines)

    return Response(
        markdown_body,
        mimetype="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe_slug}.md"'},
    )


# ─────────────────────────────────────────────
# Run the Flask App
# ─────────────────────────────────────────────

if __name__ == "__main__":
    # Validate that required environment variables are set and warn clearly
    api_key    = os.getenv("IBM_CLOUD_API_KEY", "")
    project_id = os.getenv("PROJECT_ID", "")

    if not api_key or api_key == "your_ibm_cloud_api_key_here":
        print("[WARNING] IBM_CLOUD_API_KEY is not set or is still the placeholder. Edit your .env file.")
    else:
        print(f"[OK] IBM_CLOUD_API_KEY loaded ({api_key[:6]}...{api_key[-4:]})")

    if not project_id or project_id == "your_watsonx_project_id_here":
        print("[WARNING] PROJECT_ID is not set or is still the placeholder. Edit your .env file.")
    else:
        print(f"[OK] PROJECT_ID loaded ({project_id})")

    print("🌍 AI Travel Planner Agent is starting...")
    print("📌 Open your browser at: http://127.0.0.1:5000")

    # debug=True for development; set to False for production
    app.run(debug=True, host="0.0.0.0", port=5000)
