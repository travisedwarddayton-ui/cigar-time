"""Cigar Time chat overlay — FastAPI wrapper around the expert graph (:8017).

One endpoint the UI needs: POST /api/chat {"session_id", "message"} ->
{"answer"}. Session history lives in memory (v1; the reflective per-user
graph from DESIGN.md is a later rung). GPU chat mode is ensured lazily on
the first message after idle.

DEPLOYMENT NOTE (Apostles-only box decree): run ad-hoc for tests only —
  agent/.venv/bin/python -m uvicorn agent.server:app --port 8017
Do NOT install as an enabled service without an explicit exemption.
"""
from __future__ import annotations

import json
import threading
import time
import urllib.request
from collections import OrderedDict
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel

from . import graph

app = FastAPI(title="Cigar Time")
STATIC = Path(__file__).parent / "static"

_sessions: OrderedDict[str, list] = OrderedDict()
_MAX_SESSIONS = 200
_chat_ok_until = 0.0
_swap_lock = threading.Lock()


def _ensure_chat_mode():
    """Idempotent + cheap when chat is already resident; cached for 60s."""
    global _chat_ok_until
    with _swap_lock:
        if time.monotonic() < _chat_ok_until:
            return
        req = urllib.request.Request(
            "http://127.0.0.1:8098/ensure", data=json.dumps({"mode": "chat"}).encode(),
            headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=600) as r:
            res = json.loads(r.read())
        if not res.get("ok"):
            raise RuntimeError(f"GPU not available for chat: {res}")
        _chat_ok_until = time.monotonic() + 60


class ChatIn(BaseModel):
    session_id: str
    message: str


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/health")
def health():
    return {"ok": True, "sessions": len(_sessions)}


@app.post("/api/chat")
def chat(inp: ChatIn):
    _ensure_chat_mode()
    history = _sessions.get(inp.session_id)
    answer, history = graph.ask(inp.message.strip()[:2000], history)
    _sessions[inp.session_id] = history
    _sessions.move_to_end(inp.session_id)
    while len(_sessions) > _MAX_SESSIONS:
        _sessions.popitem(last=False)
    return {"answer": answer}
