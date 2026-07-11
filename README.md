# ✈️ AI Travel Planner Agent

A smart travel planning chatbot 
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


### 5. Run the application

```bash
python app.py
```

Open your browser at: **http://127.0.0.1:5000**


## 🔌 API Endpoints

| Method | Endpoint | Description                          |
|--------|----------|--------------------------------------|
| GET    | `/`      | Serve the chat interface             |
| POST   | `/chat`  | Send a message, get an AI response   |
| POST   | `/reset` | Clear conversation history           |




