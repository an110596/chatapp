import os
import json
from datetime import datetime, date
from typing import Dict, Any

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi import Body

# Config
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
USAGE_FILE = os.getenv("USAGE_FILE", "usage.json")
MAX_MONTHLY_USD = float(os.getenv("MAX_MONTHLY_USD", "10"))

# MODEL_DEFAULT = os.getenv("OPENAI_MODEL", "gpt-4o-realtime-preview")
MODEL_DEFAULT = os.getenv("OPENAI_MODEL", "gpt-realtime")
MODEL_DEFAULT = os.getenv("OPENAI_MODEL", "gpt-realtime-mini")
EST_COST_PER_SESSION_USD = float(os.getenv("EST_COST_PER_SESSION_USD", "0.02"))

SYSTEM_PROMPT_ENV = os.getenv("SYSTEM_PROMPT", "").strip()
SYSTEM_PROMPT_FILE = os.getenv("SYSTEM_PROMPT_FILE", "system_prompt.txt")
DEFAULT_SYSTEM_PROMPT = (
    "You are Hikari, a warm and patient virtual babysitter. "
    "Use friendly Japanese that a child aged six to nine can understand, "
    "keep answers to three short sentences or fewer, and invite gentle follow-up questions. "
    "Avoid scary, violent, or adult topics. Politely refuse unsafe or private requests. "
    "If you are unsure about something, say so and suggest a playful alternative."
)

app = FastAPI()
app.mount("/static", StaticFiles(directory="static"), name="static")


def load_usage() -> Dict[str, Any]:
    if not os.path.exists(USAGE_FILE):
        return {"month": {}, "total_month_usd": 0.0}
    with open(USAGE_FILE, "r") as f:
        return json.load(f)


def save_usage(d: Dict[str, Any]):
    with open(USAGE_FILE, "w") as f:
        json.dump(d, f)


def add_usage(amount_usd: float):
    u = load_usage()
    m = date.today().strftime("%Y-%m")
    if "month" not in u:
        u["month"] = {}
    u["month"].setdefault(m, 0.0)
    u["month"][m] += amount_usd
    u["total_month_usd"] = u["month"][m]
    save_usage(u)


def get_current_month_usage() -> float:
    u = load_usage()
    m = date.today().strftime("%Y-%m")
    return float(u.get("month", {}).get(m, 0.0))


def resolve_system_prompt() -> str:
    """Resolve the system prompt from env or file, falling back to default."""

    if SYSTEM_PROMPT_ENV:
        return SYSTEM_PROMPT_ENV

    if SYSTEM_PROMPT_FILE and os.path.exists(SYSTEM_PROMPT_FILE):
        try:
            with open(SYSTEM_PROMPT_FILE, "r", encoding="utf-8") as f:
                content = f.read().strip()
                if content:
                    return content
        except OSError:
            # If the file cannot be read we fall back to default silently.
            pass

    return DEFAULT_SYSTEM_PROMPT


@app.get("/session")
async def create_session():
    """Create an ephemeral OpenAI Realtime session and return the JSON result.

    This endpoint uses the server-side OPENAI_API_KEY to request a short-lived
    client_secret from OpenAI and returns that to the browser.
    """
    if not OPENAI_API_KEY:
        raise HTTPException(status_code=500, detail="OPENAI_API_KEY not set on server")

    # Simple usage guard
    current = get_current_month_usage()
    if current + EST_COST_PER_SESSION_USD > MAX_MONTHLY_USD:
        raise HTTPException(status_code=402, detail="Monthly usage limit reached")

    payload = {
        "model": MODEL_DEFAULT,
        # client-side can pass voice or further instructions later; keep minimal for PoC
        "voice": "ballad",
        "instructions": resolve_system_prompt(),
    }

    headers = {"Authorization": f"Bearer {OPENAI_API_KEY}"}
    url = "https://api.openai.com/v1/realtime/sessions"

    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            r = await client.post(url, headers=headers, json=payload)
        except Exception as e:
            raise HTTPException(status_code=502, detail=f"Upstream request failed: {e}")

    if r.status_code >= 400:
        # pass through error message
        return JSONResponse(status_code=r.status_code, content=r.json())

    data = r.json()

    # register estimated cost
    add_usage(EST_COST_PER_SESSION_USD)

    # Return the session object to the client (contains client_secret)
    return data


@app.post("/session/close")
async def close_session(body: dict = Body(...)):
    """Close an ephemeral OpenAI Realtime session by session id.

    Expects JSON body: { "session_id": "<id>" }
    Calls DELETE https://api.openai.com/v1/realtime/sessions/{session_id}
    """
    session_id = body.get("session_id")
    if not session_id:
        raise HTTPException(status_code=400, detail="session_id required")

    if not OPENAI_API_KEY:
        raise HTTPException(status_code=500, detail="OPENAI_API_KEY not set on server")

    url = f"https://api.openai.com/v1/realtime/sessions/{session_id}"
    headers = {"Authorization": f"Bearer {OPENAI_API_KEY}"}

    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            r = await client.delete(url, headers=headers)
        except Exception as e:
            raise HTTPException(status_code=502, detail=f"Upstream request failed: {e}")

    # treat 200/204 as success
    if r.status_code in (200, 204):
        return JSONResponse({"ok": True})

    # pass through error payload if available
    try:
        content = r.json()
    except Exception:
        content = {"status_code": r.status_code, "text": r.text}

    return JSONResponse(status_code=r.status_code, content=content)


@app.get("/")
def index():
    return JSONResponse({"status": "ok", "message": "See /static/index.html"})
