"""HHEM-2.1 faithfulness scoring for the Cigar Time gate — rung 2 of grounding.

Scores each answer sentence against the turn's tool-result corpus via the shared
`hhem-gate` GPU service (:8012, same single CUDA resident Apostles uses; CPU
torch inference is banned on this box). The quote gate catches fabricated
verbatim quotes; this catches unquoted claims the data doesn't support.

Windowed pairwise usage (HHEM's premise window is ~512 tokens): corpus split
into overlapping windows, sentence supported = max score over its 6 most
lexically-relevant windows.

FAIL-OPEN: if the service is down/erroring, return None and let the quote gate
stand alone — this layer only ever makes the gate stricter. Cooldown prevents
hammering a dead service.
"""
from __future__ import annotations

import json
import re
import time
import urllib.request

HHEM_URL = "http://127.0.0.1:8012"
TIMEOUT_S = 20
_FAIL_COOLDOWN_S = 60
_last_failure = 0.0

_WIN = 1800
_OVERLAP = 300
_MAX_WINDOWS = 24
_MAX_SENTS = 12
_MAX_PAIRS_PER_REQ = 64


def _score_pairs(pairs: list[tuple[str, str]]) -> list[float]:
    out = []
    for i in range(0, len(pairs), _MAX_PAIRS_PER_REQ):
        req = urllib.request.Request(
            HHEM_URL + "/score",
            data=json.dumps({"pairs": pairs[i:i + _MAX_PAIRS_PER_REQ]}).encode(),
            headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
            out.extend(float(s) for s in json.loads(r.read())["scores"])
    return out


def _windows(corpus: str) -> list[str]:
    out, i = [], 0
    while i < len(corpus):
        out.append(corpus[i:i + _WIN])
        i += _WIN - _OVERLAP
    return out[:_MAX_WINDOWS]


def sentences(answer: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", answer) if len(s.strip()) > 25]


def score_sentences(corpus: str, answer: str) -> list[tuple[str, float]] | None:
    """[(sentence, best_score)] for each substantive sentence, or None (fail-open)."""
    global _last_failure
    corpus = (corpus or "").strip()[:24000]
    sents = sentences(answer)[:_MAX_SENTS]
    if not corpus or not sents:
        return None
    if time.monotonic() - _last_failure < _FAIL_COOLDOWN_S:
        return None
    wins = _windows(corpus)

    def overlap(win: str, sent: str) -> int:
        sw = {w for w in sent.lower().split() if len(w) > 3}
        lw = win.lower()
        return sum(1 for w in sw if w in lw)

    try:
        out = []
        for sent in sents:
            ranked = sorted(wins, key=lambda w: overlap(w, sent), reverse=True)[:6]
            out.append((sent, max(_score_pairs([(w, sent) for w in ranked]))))
        return out
    except Exception:
        _last_failure = time.monotonic()
        return None
