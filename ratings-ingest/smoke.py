"""P0 smoke test: T1 HTTP fetch -> parse -> validate -> upsert -> read back.

Proves the core data path end-to-end against real CA pages and real Mongo.
Runs on 3 grounded cases:
  4097  -> sparse legacy record (blank name) -> should QUARANTINE honestly (no fabrication)
  25000 -> fully populated Arturo Fuente     -> should be VALID with all fields
  26000 -> out-of-range                       -> HTTP 404 -> confirmed_404
"""
from __future__ import annotations

import hashlib
import sys
from typing import Optional

import requests
from pydantic import BaseModel, field_validator

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from parsers.parser import is_error_page, parse_rating  # noqa: E402
from store.mongo import get_collection, upsert_rating  # noqa: E402

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124 Safari/537.36")
BASE = "https://www.cigaraficionado.com/ratings/{id}/name/--"


class Rating(BaseModel):
    """Validation gate. Required: name + score. Missing required -> quarantine."""
    id: int
    name: str
    score: int
    vitola: Optional[str] = None
    ring_gauge: Optional[int] = None
    country_origin: Optional[str] = None
    price_usd: Optional[float] = None

    @field_validator("score")
    @classmethod
    def _score_range(cls, v):
        if not (0 <= v <= 100):
            raise ValueError(f"score {v} out of [0,100]")
        return v


def fetch_t1(rating_id: int):
    url = BASE.format(id=rating_id)
    r = requests.get(url, headers={"User-Agent": UA}, timeout=20)
    return url, r.status_code, r.text


def run(rating_id: int, coll):
    url, code, html = fetch_t1(rating_id)
    sha = hashlib.sha256(html.encode("utf-8", "replace")).hexdigest()
    print(f"\n=== id {rating_id}  http={code}  bytes={len(html)} ===")

    if code == 404 or is_error_page(html):
        doc = {"_id": rating_id, "url": url}
        upsert_rating(coll, doc, "confirmed_404", "http", sha)
        print("  -> confirmed_404 (out of range / no such rating)")
        return

    parsed = parse_rating(html, rating_id, url)
    print(f"  parsed: name={parsed['name']!r} score={parsed['score']} "
          f"vitola={parsed['vitola']!r} country={parsed['country_origin']!r} "
          f"price={parsed['price_usd']} issue={parsed['issue_date']}")

    try:
        Rating(id=rating_id, name=parsed.get("name"), score=parsed.get("score"),
               vitola=parsed.get("vitola"), ring_gauge=parsed.get("ring_gauge"),
               country_origin=parsed.get("country_origin"), price_usd=parsed.get("price_usd"))
        status = "valid"
    except Exception as e:
        status = "quarantined"
        parsed["_quarantine_reason"] = str(e)

    saved = upsert_rating(coll, parsed, status, "http", sha)
    print(f"  -> {status}" + (f"  reason={parsed.get('_quarantine_reason')}" if status == "quarantined" else ""))
    return saved


def main():
    coll = get_collection()
    for rid in (4097, 25000, 26000):
        run(rid, coll)
    print("\n=== Mongo readback (cigar_aficionado.ratings) ===")
    for d in coll.find({"_id": {"$in": [4097, 25000, 26000]}}).sort("_id", 1):
        print(f"  _id={d['_id']:>6}  status={d['_status']:<13} "
              f"name={d.get('name')!r} score={d.get('score')} "
              f"transport={d['_provenance']['transport']}")
    print(f"\n  total docs in collection: {coll.count_documents({})}")


if __name__ == "__main__":
    main()
