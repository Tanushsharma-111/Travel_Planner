"""
AI Travel Planner Agent - Flask Backend
Uses IBM Watsonx + IBM Granite to generate personalized travel plans.
Author: Travel Planner Hackathon Project
"""

import os
from flask import Flask, render_template, request, jsonify, session
from ibm_watsonx_ai import Credentials
from ibm_watsonx_ai.foundation_models import ModelInference
from ibm_watsonx_ai.metanames import GenTextParamsMetaNames as GenParams
from dotenv import load_dotenv
import uuid

# Load environment variables from .env file.
# override=True ensures values are always refreshed from .env on each reload.
load_dotenv(override=True)

# Initialize Flask app
app = Flask(__name__)

# Secret key for session management (stores conversation history per user)
app.secret_key = os.urandom(24)


def get_watsonx_model():
    """
    Create and return an IBM Granite model inference instance.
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

Include only the sections requested by the user.
Do not add extra sections unless the user asks for them.
"""


def build_messages(conversation_history: list) -> list:
    """
    Build the messages list for the Watsonx Chat API.
    Prepends the system prompt, then appends the full conversation history.
    The Chat API (model.chat) is the current standard — generate_text is deprecated.
    """
    # System message always goes first
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]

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

@app.route("/")
def index():
    """
    Serve the main chat page.
    Initializes a fresh conversation session for each visitor.
    """
    # Start a new conversation session
    session["conversation"] = []
    session["session_id"]   = str(uuid.uuid4())
    return render_template("index.html")


@app.route("/chat", methods=["POST"])
def chat():
    """
    Handle incoming chat messages from the frontend.
    Receives user message → calls IBM Granite → returns AI response.

    Request JSON:  { "message": "user text here" }
    Response JSON: { "response": "AI reply here" } or { "error": "..." }
    """
    try:
        # Parse the incoming user message
        data         = request.get_json()
        user_message = data.get("message", "").strip()

        if not user_message:
            return jsonify({"error": "Empty message received."}), 400

        # Retrieve or initialize conversation history from session
        conversation = session.get("conversation", [])

        # Append the user's message to the conversation history
        conversation.append({
            "role":    "user",
            "content": user_message
        })

        # Build the messages list and call IBM Granite via the Chat API
        model    = get_watsonx_model()
        messages = build_messages(conversation)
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

        # Append the AI response to conversation history
        conversation.append({
            "role":    "assistant",
            "content": ai_response
        })

        # Save updated conversation back to the session
        session["conversation"] = conversation
        session.modified = True

        return jsonify({"response": ai_response})

    except Exception as e:
        # Return a user-friendly error message
        error_msg = f"An error occurred while contacting IBM Watsonx: {str(e)}"
        print(f"[ERROR] {error_msg}")
        return jsonify({"error": error_msg}), 500


@app.route("/reset", methods=["POST"])
def reset():
    """
    Reset the conversation history.
    Called when the user clicks 'New Chat'.
    """
    session["conversation"] = []
    session["session_id"]   = str(uuid.uuid4())
    return jsonify({"status": "Conversation reset successfully."})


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
