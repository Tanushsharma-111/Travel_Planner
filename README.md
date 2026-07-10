# ✈️ AI Travel Planner Agent

A smart travel planning chatbot built with **Flask**, **IBM Watsonx**, and **IBM Granite**.  
Plan your dream trip through a natural conversation — get personalized itineraries, hotel recommendations, packing checklists, and more.

---

## 🖥️ Tech Stack

| Layer     | Technology                         |
|-----------|------------------------------------|
| Backend   | Python 3.13+ · Flask 3.1.3         |
| AI Model  | IBM Granite (`granite-13b-chat-v2`)|
| AI Cloud  | IBM Watsonx AI (`ibm-watsonx-ai 1.5.14`) |
| Frontend  | HTML · CSS · Vanilla JavaScript    |
| AJAX      | Fetch API (no jQuery)              |

---

## 📁 Project Structure

```
travel_planner/
├── app.py              ← Flask backend + Watsonx integration
├── templates/
│   └── index.html      ← Chat UI (ChatGPT-style)
├── static/
│   ├── style.css       ← Blue/white travel theme
│   └── script.js       ← Chat logic & AJAX calls
├── requirements.txt    ← Python dependencies
├── .env.example        ← Environment variable template
└── README.md           ← This file
```

---

## ⚙️ Setup & Installation

### 1. Clone / Download the project

```bash
git clone <your-repo-url>
cd travel_planner
```

### 2. Create a virtual environment

```bash
python -m venv venv

# Windows
venv\Scripts\activate

# macOS / Linux
source venv/bin/activate
```

> **Python 3.13 note:** All dependencies (`Flask`, `ibm-watsonx-ai`, `python-dotenv`)
> ship as pure-Python wheels. No Visual Studio Build Tools or C compiler is required.

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure IBM Watsonx credentials

Copy the example env file and fill in your credentials:

```bash
cp .env.example .env
```

Edit `.env`:

```
IBM_CLOUD_API_KEY=your_ibm_cloud_api_key_here
PROJECT_ID=your_watsonx_project_id_here
IBM_WATSONX_URL=https://us-south.ml.cloud.ibm.com
```

**Where to find your credentials:**
- **IBM_CLOUD_API_KEY** → [IBM Cloud Console](https://cloud.ibm.com) → Manage → Access (IAM) → API Keys
- **PROJECT_ID** → [IBM Watson Studio](https://dataplatform.cloud.ibm.com) → Your Project → Settings → General
- **IBM_WATSONX_URL** → Usually `https://us-south.ml.cloud.ibm.com` for the US South region

### 5. Run the application

```bash
python app.py
```

Open your browser at: **http://127.0.0.1:5000**

---

## 💬 How to Use

1. **Start a conversation** — Type your travel idea or click one of the suggestion chips.
2. **Answer follow-up questions** — The AI will ask for any missing details (dates, budget, traveller count, etc.).
3. **Receive your travel plan** — Once enough info is collected, IBM Granite generates:
   - ✈️ Day-wise itinerary
   - 🏨 Hotel recommendations
   - 🚌 Transport suggestions
   - 💰 Budget breakdown
   - 🎒 Packing checklist
   - 🌤️ Weather advice
   - 🍜 Local food recommendations
   - 💡 Travel tips

4. **Ask follow-up questions** — Continue the conversation for more details.
5. **Start over** — Click **New Trip** in the sidebar.

---

## 🔌 API Endpoints

| Method | Endpoint | Description                          |
|--------|----------|--------------------------------------|
| GET    | `/`      | Serve the chat interface             |
| POST   | `/chat`  | Send a message, get an AI response   |
| POST   | `/reset` | Clear conversation history           |

**POST /chat — Request:**
```json
{ "message": "I want to visit Paris in December" }
```

**POST /chat — Response:**
```json
{ "response": "Great choice! Paris in December is magical..." }
```

---

## 🛠️ Troubleshooting

| Problem | Solution |
|---------|----------|
| `IBM_CLOUD_API_KEY is not set` | Make sure `.env` exists and has the correct key |
| `ModuleNotFoundError` | Run `pip install -r requirements.txt` inside your venv |
| `Connection refused` | Make sure `python app.py` is running before opening the browser |
| AI returns an error | Check your IBM Watsonx credentials and project ID |

---

## 📝 Notes

- Conversation history is stored in the Flask **session** (server-side, per browser tab).
- No database is used — keep it simple for hackathon purposes.
- The model ID used is `ibm/granite-13b-chat-v2`. You can change it in `app.py` if needed.

---

## 🏆 Built For

**College Hackathon — AI/ML Track**  
3rd Year B.Tech (AI & Machine Learning)

---

*Powered by IBM Watsonx & IBM Granite* ⚡
