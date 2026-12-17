"""FastAPI server for the Réglo Option C chatbot.

Endpoints:
  GET  /                → static/index.html
  POST /api/chat        → { session_id, message } → serialized result
  POST /api/reset       → { session_id } → { ok: true }
  GET  /api/history     → ?session_id=… → list of memory turns
"""

import sys
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

APP_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = APP_DIR.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.chat import Chatbot
from src.generate import TEXTS, load_resources

STATIC_DIR = APP_DIR / "static"

app = FastAPI(title="Réglo Chat")

# Shared across all sessions — the embedder + chunk index load once.
RESOURCES = load_resources()
SESSIONS: dict[str, Chatbot] = {}


class ChatRequest(BaseModel):
    session_id: str
    message: str


class ResetRequest(BaseModel):
    session_id: str


def get_bot(session_id: str) -> Chatbot:
    bot = SESSIONS.get(session_id)
    if bot is None:
        bot = Chatbot(res=RESOURCES)
        SESSIONS[session_id] = bot
    return bot


def serialize_result(result: dict, res: dict) -> dict:
    """Flatten the internal result dict into a presentation-friendly shape."""
    kind = result["kind"]
    router = result["router"]

    out = {
        "kind": kind,
        "route": result["route"],
        "router": {
            "score": round(router["score"], 3),
            "margin": round(router["margin"], 3),
            "fallback_used": bool(router["fallback_used"]),
            "demoted": bool(router["demoted"]),
        },
    }

    if kind == "chat":
        out["answer"] = result["reply"]
        return out

    if kind == "meta":
        out["answer"] = result["reply"]["answer"]
        out["verbose"] = {"latency_s": result["reply"]["latency_s"]}
        return out

    # rag
    record = result["record"]
    parsed = record["parsed"]
    checks = record["checks"]
    t = TEXTS.get(parsed["lang"], TEXTS["fr"])

    out["answer"] = parsed["answer"] or t["contact"]
    out["lang"] = parsed["lang"]
    out["found"] = parsed["found"]
    out["disclaimer"] = t["disclaimer"]

    if parsed["found"]:
        chunk = next(
            (c for c in res["chunks"] if c["chunk_id"] == parsed["chunk_id"]),
            None,
        )
        doc = res["docs"].get(chunk["doc_id"], {}) if chunk else {}
        out["source"] = {
            "title": doc.get("title") or (chunk["doc_id"] if chunk else ""),
            "section": chunk["heading_path"] if chunk else "",
            "date": doc.get("version_date") or None,
            "url": doc.get("url") or None,
        }
        if checks["quote_ok"]:
            out["quote"] = parsed["quote"]
        else:
            out["quote"] = None
            out["quote_unverified"] = True
    else:
        out["not_found_note"] = t["contact"]

    out["verbose"] = {
        "shaped_query": result["decision"].shaped_query,
        "chunks": record["candidates"][:5],
        "tokens": record["tokens"],
        "latency_s": record["latency_s"],
        "checks": checks,
    }
    return out


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.post("/api/chat")
def chat(req: ChatRequest):
    bot = get_bot(req.session_id)
    try:
        result = bot.ask(req.message)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    bot.record_turn(result)
    return serialize_result(result, bot.res)


@app.post("/api/reset")
def reset(req: ResetRequest):
    bot = SESSIONS.get(req.session_id)
    if bot:
        bot.memory.clear()
    return {"ok": True}


@app.get("/api/history")
def history(session_id: str):
    bot = SESSIONS.get(session_id)
    if not bot:
        return {"turns": []}
    turns = [
        {
            "question": t.question,
            "route": t.route,
            "shaped_query": t.shaped_query,
            "answer_preview": (t.answer[:200] + "…") if len(t.answer) > 200 else t.answer,
            "cited_chunk_ids": t.cited_chunk_ids,
            "timestamp": t.timestamp,
        }
        for t in bot.memory.turns
    ]
    return {"turns": turns}


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")