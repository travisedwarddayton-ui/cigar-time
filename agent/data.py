"""Read-only lakehouse access layer for the Cigar Time expert agent.

Everything the agent can say about a cigar comes from here. Lance is opened
read-only (the lake is the only copy of the corpus); small tables are
materialized once into an in-memory DuckDB, big tables (social posts,
commentary) are scanned lazily with filter pushdown.

Runtime is chat-XOR-embed on the single 4090, so there is NO query-time
embedding: semantic similarity comes from the precomputed `product_neighbors`
table (built by hub/build_neighbors.py from product_hub_vec).
"""
from __future__ import annotations

import functools
import json
import re

import duckdb
import lance

LAKE = "/mnt/projects/Deathstar-Lakehouse/lance/Cigar"


def _ds(name):
    return lance.dataset(f"{LAKE}/{name}.lance")


@functools.lru_cache(maxsize=1)
def con() -> duckdb.DuckDBPyConnection:
    c = duckdb.connect()  # in-memory, nothing ever written to the lake
    c.register("hub", _ds("product_hub").to_table())
    c.register("ca_match", _ds("ca_product_match").to_table(
        columns=["ca_id", "product_id", "score", "dist"]))
    c.register("ca", _ds("ratings").to_table(
        columns=["ca_id", "name", "vitola", "score", "price_usd", "tasting_note",
                 "publication", "issue_date"]))
    c.register("commentary_units", _ds("commentary_units").to_table(
        columns=["cigar_name", "kind", "title", "video_id", "text"]))
    try:
        c.register("neighbors", _ds("product_neighbors").to_table())
    except Exception:
        pass  # neighbors not built yet; similar_cigars degrades to SQL fallback
    return c


@functools.lru_cache(maxsize=1)
def _video_meta() -> dict:
    return {r["id"]: r for r in _ds("video_attribution").to_table(
        columns=["id", "channel", "title", "url"]).to_pylist()}


def rows(query: str, params=None) -> list[dict]:
    cur = con().execute(query, params or [])
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


CARD_COLS = ("product_id, name, line_name, manufacturer, origin, wrapper, wrapper_color, "
             "binder, filler, shape, strength, length, ring_gauge, single_price_min, "
             "single_price_max, box_price_min, box_price_max, star_avg, star_count, "
             "n_social_posts, n_ca_reviews, ca_score_avg, ca_score_max, ca_vitola, "
             "ca_tasting_note, description")


def product_card(product_id: float) -> dict | None:
    r = rows(f"SELECT {CARD_COLS} FROM hub WHERE product_id = ?", [product_id])
    return r[0] if r else None


def social_quotes(product_id: float, k: int = 5) -> list[dict]:
    t = _ds("neptune_social_posts").to_table(
        columns=["product_id", "text", "likes", "created_on", "location"],
        filter=f"product_id = {float(product_id)}").to_pylist()
    t = [q for q in t if q["text"] and len(q["text"].strip()) > 25]
    t.sort(key=lambda q: q["likes"] or 0, reverse=True)
    return [{"source": "store shopper post", "text": q["text"][:400],
             "likes": int(q["likes"] or 0), "date": (q["created_on"] or "")[:10]}
            for q in t[:k]]


def ca_reviews(product_id: float, k: int = 4) -> list[dict]:
    return rows("""
        SELECT ca.name, ca.vitola, ca.score, ca.tasting_note, ca.publication,
               ca.issue_date, ca.price_usd
        FROM ca_match m JOIN ca USING (ca_id)
        WHERE m.product_id = ?
        ORDER BY ca.issue_date DESC NULLS LAST LIMIT ?""", [product_id, k])


_WORD = re.compile(r"[a-z0-9]+")


def commentary(product_name: str, k: int = 4) -> list[dict]:
    """Video commentary mentioning this cigar, cited to channel/video."""
    toks = [t for t in _WORD.findall(product_name.lower()) if len(t) > 2][:4]
    units = []
    while toks and not units:  # back off trailing tokens (vitola suffixes etc.)
        cond = " AND ".join(["contains(lower(cigar_name), ?)"] * len(toks))
        units = con().execute(
            f"""SELECT cigar_name, kind, title, video_id, text
                FROM commentary_units WHERE {cond} LIMIT ?""", [*toks, k]).fetchall()
        toks = toks[:-1]
    vids = _video_meta()
    out = []
    for cigar_name, kind, title, video_id, text in units:
        v = vids.get(video_id, {})
        out.append({"source": "video commentary", "cigar": cigar_name,
                    "channel": v.get("channel") or "unknown channel",
                    "video": v.get("title") or title, "url": v.get("url"),
                    "text": (text or "")[:400]})
    return out


def similar(product_id: float, k: int = 6) -> list[dict]:
    try:
        return rows(f"""
            SELECT n.rank, n.sim, {CARD_COLS.replace('product_id,', 'h.product_id,')}
            FROM neighbors n JOIN hub h ON h.product_id = n.neighbor_id
            WHERE n.product_id = ? ORDER BY n.rank LIMIT ?""", [product_id, k])
    except Exception:
        base = product_card(product_id)
        if not base:
            return []
        return rows("""
            SELECT * FROM hub
            WHERE product_id <> ? AND strength = ? AND (line_name = ? OR wrapper = ?)
            ORDER BY star_count DESC NULLS LAST LIMIT ?""",
            [product_id, base["strength"], base["line_name"], base["wrapper"], k])


def to_json(obj, limit=6000) -> str:
    s = json.dumps(obj, default=str, ensure_ascii=False)
    return s if len(s) <= limit else s[:limit] + '… (truncated)"'
