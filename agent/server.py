"""Cigar Time chat overlay — FastAPI wrapper around the expert graph (:8017).

One endpoint the UI needs: POST /api/chat {"session_id", "message"} ->
{"answer"}. Session history lives in memory (v1; the reflective per-user
graph from DESIGN.md is a later rung). GPU chat mode is ensured lazily on
the first message after idle.

DEPLOYMENT (2026-08-09): the old Apostles-only box decree is REMOVED — this may run
as a persistent enabled service on this box, no exemption required. Ad-hoc run:
  agent/.venv/bin/python -m uvicorn agent.server:app --port 8017
The only standing constraint is GPU contention: the single 4090 is chat XOR embed
via the swap service :8098, so a long-lived unit shares chat mode with everything
else that wants vLLM :8000.
"""
from __future__ import annotations

import json
import threading
import time
import urllib.request
from collections import OrderedDict
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

from . import graph

app = FastAPI(title="Cigar Time")
STATIC = Path(__file__).parent / "static"

# Channel-brain token (Hermes relay auth) — same transport-never-brain pattern
# as the Apostles channel layer: Hermes mans the channel, every answer comes
# through the gated graph. Token minted on first run, chmod 600.
_TOKEN_PATH = Path.home() / ".cigar-time" / "channel_token"


def _channel_token() -> str:
    if not _TOKEN_PATH.exists():
        import secrets
        _TOKEN_PATH.parent.mkdir(mode=0o700, exist_ok=True)
        _TOKEN_PATH.write_text(secrets.token_hex(32))
        _TOKEN_PATH.chmod(0o600)
    return _TOKEN_PATH.read_text().strip()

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


# ---------- Hermes channel-brain: OpenAI-compatible /channel-llm/v1 ----------

def _auth(request: Request):
    tok = (request.headers.get("Authorization") or "").removeprefix("Bearer ").strip()
    if tok != _channel_token():
        raise HTTPException(401, "bad channel token")


@app.get("/channel-llm/v1/models")
def channel_models(request: Request):
    _auth(request)
    return {"object": "list", "data": [{"id": "cigar-time", "object": "model"}]}


@app.post("/channel-llm/v1/chat/completions")
async def channel_completions(request: Request):
    _auth(request)
    body = await request.json()
    # Drop the relay's system prompt — the graph injects its own persona and
    # grounding rules; Hermes is transport, never brain.
    msgs = [m for m in body.get("messages", [])
            if m.get("role") in ("user", "assistant") and m.get("content")]
    if not msgs or msgs[-1]["role"] != "user":
        raise HTTPException(400, "last message must be from user")
    _ensure_chat_mode()
    answer, _ = graph.ask(str(msgs[-1]["content"])[:2000], msgs[:-1])
    resp = {"id": "cigar-0", "object": "chat.completion", "model": "cigar-time",
            "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant", "content": answer}}]}
    if body.get("stream"):
        def sse():
            chunk = {"id": "cigar-0", "object": "chat.completion.chunk",
                     "model": "cigar-time",
                     "choices": [{"index": 0, "delta": {"role": "assistant",
                                                        "content": answer},
                                  "finish_reason": None}]}
            yield f"data: {json.dumps(chunk)}\n\n"
            done = {**chunk, "choices": [{"index": 0, "delta": {},
                                          "finish_reason": "stop"}]}
            yield f"data: {json.dumps(done)}\n\ndata: [DONE]\n\n"
        return StreamingResponse(sse(), media_type="text/event-stream")
    return resp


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
