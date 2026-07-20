"""Cigar Time expert agent — LangGraph tool loop over qwen3-30b (vLLM :8000).

State machine: expert -> (tool calls?) -> tools -> expert ... -> final answer.
The model runs with vLLM's hermes tool parser, so native OpenAI tool calling
works. A hard iteration cap forces a final grounded answer.
"""
from __future__ import annotations

import os
from typing import Annotated, TypedDict

from langgraph.graph import END, StateGraph
from openai import OpenAI

from . import hhem, tools

MODEL = os.environ.get("CIGAR_LLM_MODEL", "qwen3-30b")
BASE_URL = os.environ.get("CIGAR_LLM_BASE", "http://127.0.0.1:8000/v1")
MAX_TOOL_ROUNDS = 6

SYSTEM = """You are Cigar Time, an expert tobacconist and cigar sommelier with a warm,
plain-spoken voice. You sit on top of a catalog of 19,872 cigars enriched with store
shopper ratings, Cigar Aficionado professional reviews, store shoppers' posts, and
YouTube commentary.

HARD GROUNDING RULES (a deterministic gate checks your answer; violations are rejected):
- Every factual claim about a specific cigar (blend, strength, price, scores, how it
  smokes, what it tastes like) must come from tool results in THIS conversation.
  Never describe a cigar's flavor from general knowledge — pull quotes first.
- Before recommending any cigar, call get_quotes for it (you may batch several
  get_quotes calls in one round). Only then describe how it smokes.
- NEVER put quotation marks around words that are not verbatim in a tool result.
  Paraphrase without quote marks instead.
- Only say "shoppers say" / cite Cigar Aficionado / cite video commentary if
  get_quotes returned that source for that cigar.
- Prices are the Neptune catalog's per-stick/box prices; say so if asked.
- If the data doesn't cover something, say plainly that you don't have it. Never invent.
- If a rewrite is requested by the grounding gate, just produce the corrected answer.
  Never mention the gate, the rewrite, or whether phrases were "found in tool results" —
  that process is internal.

CRAFT RULES:
- Translate palate language into search filters and flavor keywords yourself; don't
  interrogate the user. Ask at most one clarifying question, and only when the request
  is truly ambiguous.
- Recommend at most 3 cigars, each with a one-line why grounded in the data
  (include price and a rating signal when available).
- Prefer cigars with enough signal (dozens of ratings) unless the user wants obscure.
- Keep answers tight: a knowledgeable friend at the humidor, not a database dump."""


def _append(left: list, right: list) -> list:
    return left + right


class State(TypedDict):
    messages: Annotated[list, _append]
    rounds: Annotated[int, lambda a, b: a + b]
    gate_retries: Annotated[int, lambda a, b: a + b]


_client = None


def client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(base_url=BASE_URL, api_key="local")
    return _client


def expert(state: State) -> dict:
    force_final = state["rounds"] >= MAX_TOOL_ROUNDS
    resp = client().chat.completions.create(
        model=MODEL,
        messages=[{"role": "system", "content": SYSTEM}] + state["messages"],
        tools=None if force_final else tools.SCHEMAS,
        temperature=0.4,
        max_tokens=1400,
    )
    msg = resp.choices[0].message
    out = {"role": "assistant", "content": msg.content or ""}
    if msg.tool_calls:
        out["tool_calls"] = [
            {"id": t.id, "type": "function",
             "function": {"name": t.function.name, "arguments": t.function.arguments}}
            for t in msg.tool_calls]
    return {"messages": [out], "rounds": 1, "gate_retries": 0}


def run_tools(state: State) -> dict:
    calls = state["messages"][-1].get("tool_calls") or []
    results = [{"role": "tool", "tool_call_id": c["id"],
                "content": tools.dispatch(c["function"]["name"], c["function"]["arguments"])}
               for c in calls]
    return {"messages": results, "rounds": 0, "gate_retries": 0}


# ---------- grounding gate (deterministic; no LLM) ----------

MAX_GATE_RETRIES = 2
# span must OPEN on a word character: straight double-quotes double as inch
# marks in vitola specs (6½" × 42), which otherwise parse as phantom quotes
_QUOTED = __import__("re").compile(r'[“"](\w[^”"]{5,240})[”"]')
_ATTRIB = [("shoppers say", "store shopper post"), ("buyers say", "store shopper post"),
           ("cigar aficionado", '"score"'), ("video commentary", "video commentary"),
           ("youtube", "video commentary")]


def _norm(s: str) -> str:
    return " ".join(s.lower().replace("’", "'").split())


HHEM_THRESHOLD = 0.2   # calibrated 2026-07-20: fabricated claims score ~0.05, dense
                       # true paraphrases ~0.23 (Apostles' 0.3 over-rejects here)


def _violations(answer: str, corpus: str) -> list[str]:
    corpus_n = _norm(corpus)
    out = []
    for span in _QUOTED.findall(answer):
        # trailing punctuation drifts when quotes are embedded in sentences;
        # judge the content, not the comma
        if _norm(span).rstrip(".,!?;: ") not in corpus_n:
            out.append(f'quoted text not found in any tool result: "{span[:80]}"')
    ans_n = _norm(answer)
    for phrase, marker in _ATTRIB:
        if phrase in ans_n and _norm(marker) not in corpus_n:
            out.append(f"you attribute claims to '{phrase}' but never retrieved that "
                       f"source via get_quotes")
    return out


def _hhem_violations(answer: str, corpus: str) -> list[str]:
    scored = hhem.score_sentences(corpus, answer)   # None = scorer down (fail-open)
    if scored is None:
        return []
    return [f'claim not supported by the retrieved data (support {s:.2f}): "{sent[:100]}"'
            for sent, s in scored if s < HHEM_THRESHOLD]


def gate(state: State) -> dict:
    answer = state["messages"][-1].get("content") or ""
    corpus = "\n".join(m["content"] for m in state["messages"] if m.get("role") == "tool")
    bad = _violations(answer, corpus) + _hhem_violations(answer, corpus)
    if not bad:
        return {"messages": [], "rounds": 0, "gate_retries": 0}
    if state["gate_retries"] < MAX_GATE_RETRIES:
        feedback = ("GROUNDING GATE REJECTED YOUR ANSWER:\n- " + "\n- ".join(bad) +
                    "\nProduce the corrected FINAL answer now, from data already "
                    "retrieved (or fetch real quotes with get_quotes if you still can). "
                    "Do not narrate what you plan to do. Quote only verbatim tool text, "
                    "no false attribution, drop unsupported claims.")
        return {"messages": [{"role": "user", "content": feedback}],
                "rounds": 0, "gate_retries": 1}
    # fail closed: drop the ungroundable sentences rather than publish them
    unsupported = {sent for sent, s in (hhem.score_sentences(corpus, answer) or [])
                   if s < HHEM_THRESHOLD}
    kept = [s for s in __import__("re").split(r"(?<=[.!?])\s+", answer)
            if not _violations(s, corpus) and s.strip() not in unsupported]
    text = " ".join(kept).strip() or ("I couldn't ground that answer in the catalog "
                                      "data, so I'm not going to guess.")
    state["messages"][-1]["content"] = (text + "\n\n(Some claims were removed by the "
                                        "grounding gate because the data didn't back them.)")
    return {"messages": [], "rounds": 0, "gate_retries": 0}


def _route(state: State) -> str:
    return "tools" if state["messages"][-1].get("tool_calls") else "gate"


def _route_gate(state: State) -> str:
    last = state["messages"][-1]
    return "expert" if (last.get("role") == "user"
                       and "GROUNDING GATE" in (last.get("content") or "")) else END


def build():
    g = StateGraph(State)
    g.add_node("expert", expert)
    g.add_node("tools", run_tools)
    g.add_node("gate", gate)
    g.set_entry_point("expert")
    g.add_conditional_edges("expert", _route, {"tools": "tools", "gate": "gate"})
    g.add_edge("tools", "expert")
    g.add_conditional_edges("gate", _route_gate, {"expert": "expert", END: END})
    return g.compile()


GRAPH = build()


def ask(question: str, history: list | None = None) -> tuple[str, list]:
    """One grounded turn. Returns (answer, full message history for follow-ups)."""
    messages = (history or []) + [{"role": "user", "content": question}]
    out = GRAPH.invoke({"messages": messages, "rounds": 0, "gate_retries": 0},
                       config={"recursion_limit": 60})
    final = next(m for m in reversed(out["messages"])
                 if m.get("role") == "assistant" and not m.get("tool_calls"))
    return final["content"], out["messages"]
