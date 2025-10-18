"""
backend/main.py
---------------
FastAPI backend for the VERA‑Tutor application.
Connects to Poe using your browser session cookies (p‑b, optionally p‑lat).
Works even if only p‑b exists.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import os
import json
from dotenv import load_dotenv

# ---------------------------------------------------------------------
# 1️⃣ Load environment variables
# ---------------------------------------------------------------------
load_dotenv()

POE_PB = os.getenv("POE_PB")        # required
POE_PLAT = os.getenv("POE_PLAT", "")  # optional, may be missing
POE_BOT_HANDLE = os.getenv("POE_BOT_HANDLE")

if not POE_PB:
    raise ValueError("Missing POE_PB in your .env file")
if not POE_BOT_HANDLE:
    raise ValueError("Missing POE_BOT_HANDLE in your .env file")

# ---------------------------------------------------------------------
# 2️⃣ Initialize Poe client
# ---------------------------------------------------------------------
try:
    from poe_api_wrapper import PoeApi
except ImportError:
    raise ImportError(
        "Package 'poe-api-wrapper' not found. "
        "Install it with: pip install poe-api-wrapper==1.1.5"
    )

# Build cookies dictionary
cookies = {"p-b": POE_PB}
if POE_PLAT:
    cookies["p-lat"] = POE_PLAT  # include only if present

# Create Poe API client
try:
    client = PoeApi(cookies=cookies)
except Exception as e:
    raise RuntimeError(f"Error creating Poe client: {e}")

# ---------------------------------------------------------------------
# 3️⃣ Initialize FastAPI
# ---------------------------------------------------------------------
app = FastAPI(title="VERA Tutor Backend (Cookie Auth)")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # allow all for now; restrict in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------
# 4️⃣ Models
# ---------------------------------------------------------------------
class AnswerRequest(BaseModel):
    question_index: int
    selected: int

# ---------------------------------------------------------------------
# 5️⃣ Get question from Poe
# ---------------------------------------------------------------------
def get_question_from_poe(topic: str = "linear algebra"):
    """
    Ask your Poe bot to generate one multiple-choice question.
    Expect JSON like:
    {
        "question": "...",
        "options": ["A","B","C","D"],
        "answer": 1,
        "explanation": "..."
    }
    """
    prompt = (
        f"Generate one multiple-choice question on {topic}. "
        f"Return ONLY valid JSON with keys: "
        f"question, options (list of 4), answer (0-based index), explanation. "
        f"No markdown, no commentary, no code fences."
    )

    response_text = ""
    try:
        for chunk in client.send_message(POE_BOT_HANDLE, prompt):
            if isinstance(chunk, dict) and "data" in chunk and "text" in chunk["data"]:
                response_text += chunk["data"]["text"]
    except Exception as e:
        raise Exception(f"Poe communication error: {e}")

    response_text = response_text.strip()

    try:
        q = json.loads(response_text)
    except json.JSONDecodeError as e:
        raise Exception(f"JSON parse failed: {e}\nRaw output:\n{response_text}")

    for key in ("question", "options", "answer", "explanation"):
        if key not in q:
            raise ValueError(f"Invalid JSON from Poe bot: missing '{key}'. Raw: {q}")

    return q

# ---------------------------------------------------------------------
# 6️⃣ API Endpoints
# ---------------------------------------------------------------------
@app.get("/")
def root():
    return {"message": "✅ VERA‑Tutor backend running (cookie auth)."}


@app.get("/question")
def get_question(topic: str = "linear algebra"):
    try:
        q = get_question_from_poe(topic)
        return {
            "index": 0,
            "question": q["question"],
            "options": q["options"],
        }
    except Exception as e:
        return {"error": str(e)}


@app.post("/answer")
def check_answer(data: AnswerRequest):
    """
    Checks a user's answer against the correct one.
    (Demo reloads a new question each time; store cached questions for production.)
    """
    try:
        q = get_question_from_poe()
        correct = data.selected == q.get("answer", 0)
        return {
            "correct": correct,
            "explanation": q.get("explanation", "No explanation provided.")
        }
    except Exception as e:
        return {"error": str(e)}