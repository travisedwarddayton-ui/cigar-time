"""LangGraph spine for the Cigar Aficionado ingest.

Phases (durable store = Mongo = checkpoint; resumable on re-run):
    seed → discover → crawl → reconcile → report

Range bounded by live-probed id ceiling (DESIGN.md / STATE.md). Re-running resumes
exactly: discover only returns ids not already terminal in Mongo.
"""
from __future__ import annotations

import os
import sys
import time
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from browser_crawl import browser_crawl  # noqa: E402
from crawler import discover_ids, reconcile  # noqa: E402
from store.mongo import get_collection  # noqa: E402

LO = int(os.environ.get("CA_LO", "1"))
HI = int(os.environ.get("CA_HI", "27000"))      # live ceiling 26983 + buffer (2026-06-28)
# T2 real-browser transport: site WAF fingerprint-blocks plain HTTP (403), real
# Chromium gets 200. Pool kept modest to stay under the WAF rate trigger.
POOL = int(os.environ.get("CA_POOL", "4"))


class S(TypedDict, total=False):
    lo: int
    hi: int
    todo: list[int]
    counts: dict
    recon: dict


def n_seed(s: S) -> S:
    print(f"[seed] id range [{LO}..{HI}], browser pool={POOL}", flush=True)
    return {"lo": LO, "hi": HI}


def n_discover(s: S) -> S:
    coll = get_collection()
    todo = discover_ids(coll, s["lo"], s["hi"])
    print(f"[discover] {len(todo)} ids remaining (of {s['hi']-s['lo']+1}); "
          f"{s['hi']-s['lo']+1-len(todo)} already terminal", flush=True)
    return {"todo": todo}


def n_crawl(s: S) -> S:
    coll = get_collection()
    if not s["todo"]:
        print("[crawl] nothing to do — already complete", flush=True)
        return {"counts": {}}
    t0 = time.time()
    counts = browser_crawl(coll, s["todo"], pool_size=POOL,
                           log=lambda m: print(m, flush=True))
    print(f"[crawl] done in {time.time()-t0:.0f}s: {counts}", flush=True)
    return {"counts": counts}


def n_reconcile(s: S) -> S:
    coll = get_collection()
    recon = reconcile(coll, s["lo"], s["hi"])
    print(f"[reconcile] complete={recon['complete']} "
          f"terminal={recon['terminal']}/{recon['expected']} "
          f"missing={recon['missing_count']}", flush=True)
    return {"recon": recon}


def n_report(s: S) -> S:
    r = s["recon"]
    b = r["breakdown"]
    print("\n========== INGEST REPORT ==========", flush=True)
    print(f"range            : {r['range']}", flush=True)
    print(f"valid ratings    : {b['valid']}", flush=True)
    print(f"confirmed_404    : {b['confirmed_404']}", flush=True)
    print(f"quarantined      : {b['quarantined']}", flush=True)
    print(f"terminal/expected: {r['terminal']}/{r['expected']}", flush=True)
    print(f"COMPLETE (100%)  : {r['complete']}", flush=True)
    if not r["complete"]:
        print(f"  missing sample : {r['missing_sample']}", flush=True)
    print("===================================", flush=True)
    return {}


def build():
    g = StateGraph(S)
    g.add_node("seed", n_seed)
    g.add_node("discover", n_discover)
    g.add_node("crawl", n_crawl)
    g.add_node("reconcile", n_reconcile)
    g.add_node("report", n_report)
    g.add_edge(START, "seed")
    g.add_edge("seed", "discover")
    g.add_edge("discover", "crawl")
    g.add_edge("crawl", "reconcile")
    g.add_edge("reconcile", "report")
    g.add_edge("report", END)
    return g.compile()


if __name__ == "__main__":
    build().invoke({}, {"recursion_limit": 50})
