"""Crawl logic: process one id, discover remaining work, batch-crawl, reconcile.

Resumable by construction: the durable Mongo store IS the checkpoint. discover_ids
returns only ids not already terminal, so a killed run resumes with zero rework.
"""
from __future__ import annotations

import hashlib
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from parsers.parser import is_error_page, parse_rating  # noqa: E402
from schema import classify  # noqa: E402
from store.mongo import upsert_rating  # noqa: E402
from transports.http import fetch_t1, make_session  # noqa: E402

TERMINAL = {"valid", "quarantined", "confirmed_404"}
# "blocked" is NON-terminal on purpose: a WAF/IP block is not data. It is retried
# (discover re-includes it) and counts as MISSING in reconcile — never false-complete.
NON_TERMINAL = {"blocked"}
_local = threading.local()


def _session():
    if not hasattr(_local, "s"):
        _local.s = make_session()
    return _local.s


def process_one(coll, rating_id: int) -> str:
    """Fetch → classify → upsert. Returns terminal status."""
    url, code, html = fetch_t1(_session(), rating_id)
    sha = hashlib.sha256(html.encode("utf-8", "replace")).hexdigest() if html else None

    if code == 404 or (code == 200 and is_error_page(html)):
        upsert_rating(coll, {"_id": rating_id, "url": url}, "confirmed_404", "http", sha)
        return "confirmed_404"

    if code != 200:  # 403 block / transient exhausted (-1) / unexpected → NON-terminal
        upsert_rating(coll, {"_id": rating_id, "url": url,
                             "_block_reason": f"http={code}"}, "blocked", "http", sha)
        return "blocked"

    parsed = parse_rating(html, rating_id, url)
    status, reason = classify(parsed)
    if reason:
        parsed["_quarantine_reason"] = reason
    upsert_rating(coll, parsed, status, "http", sha)
    return status


def discover_ids(coll, lo: int, hi: int) -> list[int]:
    """Ids in [lo,hi] not yet terminal in Mongo (idempotent resume)."""
    done = {d["_id"] for d in coll.find(
        {"_id": {"$gte": lo, "$lte": hi}, "_status": {"$in": list(TERMINAL)}},
        {"_id": 1})}
    return [i for i in range(lo, hi + 1) if i not in done]


def crawl(coll, ids: list[int], *, workers: int = 8, log=print, progress_every: int = 500) -> dict:
    counts = {"valid": 0, "quarantined": 0, "confirmed_404": 0, "blocked": 0}
    done = 0
    total = len(ids)
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(process_one, coll, i): i for i in ids}
        for fut in as_completed(futs):
            try:
                counts[fut.result()] += 1
            except Exception as e:  # never crash the whole crawl on one id
                rid = futs[fut]
                upsert_rating(coll, {"_id": rid, "_quarantine_reason": f"worker_error {e}"},
                              "quarantined", "http", None)
                counts["quarantined"] += 1
            done += 1
            if done % progress_every == 0 or done == total:
                log(f"  crawled {done}/{total}  valid={counts['valid']} "
                    f"404={counts['confirmed_404']} quar={counts['quarantined']} "
                    f"blocked={counts['blocked']}")
    return counts


def reconcile(coll, lo: int, hi: int) -> dict:
    """Completeness gate: every id in [lo,hi] must be terminal."""
    terminal_ids = {d["_id"] for d in coll.find(
        {"_id": {"$gte": lo, "$lte": hi}, "_status": {"$in": list(TERMINAL)}}, {"_id": 1})}
    missing = [i for i in range(lo, hi + 1) if i not in terminal_ids]
    breakdown = {s: coll.count_documents({"_id": {"$gte": lo, "$lte": hi}, "_status": s})
                 for s in TERMINAL}
    return {"range": [lo, hi], "expected": hi - lo + 1, "terminal": len(terminal_ids),
            "missing_count": len(missing), "missing_sample": missing[:20],
            "complete": len(missing) == 0, "breakdown": breakdown}
