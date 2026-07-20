"""Async T2 browser crawl engine: navigate → parse → validate → upsert, bounded concurrency.

Same terminal-state semantics as the T1 crawler; 'blocked' stays NON-terminal so a WAF
block never counts as completeness. Resumable: Mongo is the checkpoint.
"""
from __future__ import annotations

import asyncio
import hashlib
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from parsers.parser import is_error_page, parse_rating  # noqa: E402
from schema import classify  # noqa: E402
from store.mongo import upsert_rating  # noqa: E402
from transports.browser import BrowserPool  # noqa: E402


def _persist(coll, rating_id, url, status, html):
    sha = hashlib.sha256(html.encode("utf-8", "replace")).hexdigest() if html else None
    if status == 404 or (status == 200 and is_error_page(html)):
        upsert_rating(coll, {"_id": rating_id, "url": url}, "confirmed_404", "browser", sha)
        return "confirmed_404"
    if status != 200:  # 403 block / nav error → NON-terminal, retried next run
        upsert_rating(coll, {"_id": rating_id, "url": url, "_block_reason": f"status={status}"},
                      "blocked", "browser", sha)
        return "blocked"
    parsed = parse_rating(html, rating_id, url)
    st, reason = classify(parsed)
    if reason:
        parsed["_quarantine_reason"] = reason
    upsert_rating(coll, parsed, st, "browser", sha)
    return st


async def _crawl(coll, ids, pool_size, log, progress_every):
    counts = {"valid": 0, "quarantined": 0, "confirmed_404": 0, "blocked": 0}
    done = 0
    total = len(ids)
    async with BrowserPool(size=pool_size) as pool:
        sem = asyncio.Semaphore(pool_size)

        async def one(rid):
            nonlocal done
            async with sem:
                url, status, html = await pool.fetch(rid)
                st = await asyncio.to_thread(_persist, coll, rid, url, status, html)
            counts[st] += 1
            done += 1
            if done % progress_every == 0 or done == total:
                log(f"  crawled {done}/{total}  valid={counts['valid']} "
                    f"404={counts['confirmed_404']} quar={counts['quarantined']} "
                    f"blocked={counts['blocked']}")

        await asyncio.gather(*(one(i) for i in ids))
    return counts


def browser_crawl(coll, ids, *, pool_size=4, log=print, progress_every=250):
    if not ids:
        return {}
    return asyncio.run(_crawl(coll, ids, pool_size, log, progress_every))
