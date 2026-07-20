"""Grounded tools for the Cigar Time expert — OpenAI function schemas + dispatch.

Every tool returns real lakehouse rows; the agent may only assert what these
return. search_cigars is deliberately SQL-shaped (the LLM translates palate
language into filters + keywords) because there is no query-time embedding.
"""
from __future__ import annotations

import json

from . import data

_SEARCH_SORT = {
    "popularity": "n_social_posts DESC NULLS LAST",
    "stars": "star_avg DESC NULLS LAST",
    "ca_score": "ca_score_avg DESC NULLS LAST",
    "price_low": "single_price_min ASC NULLS LAST",
    "price_high": "single_price_min DESC NULLS LAST",
}

SCHEMAS = [
    {"type": "function", "function": {
        "name": "search_cigars",
        "description": ("Search the 19,872-cigar catalog with structured filters plus free-text "
                        "keywords matched against name, description and professional tasting "
                        "notes. Translate the drinker's palate language into keywords "
                        "(e.g. 'creamy', 'espresso', 'pepper') and filters."),
        "parameters": {"type": "object", "properties": {
            "keywords": {"type": "array", "items": {"type": "string"},
                         "description": "flavor/aroma/character words; ALL must match"},
            "strength": {"type": "string",
                         "description": "Mild | Mild-Medium | Medium | Medium-Full | Full"},
            "origin": {"type": "string"},
            "wrapper_contains": {"type": "string"},
            "shape": {"type": "string", "description": "e.g. Robusto, Toro, Torpedo, Churchill"},
            "price_max": {"type": "number", "description": "max USD per single stick"},
            "price_min": {"type": "number"},
            "min_stars": {"type": "number", "description": "min store rating 0-5"},
            "min_star_count": {"type": "integer",
                               "description": "min number of store ratings (use >=20 for reliable)"},
            "min_ca_score": {"type": "number", "description": "min Cigar Aficionado score 0-100"},
            "sort": {"type": "string",
                     "enum": list(_SEARCH_SORT), "description": "default popularity"},
            "limit": {"type": "integer", "description": "max 12, default 8"},
        }},
    }},
    {"type": "function", "function": {
        "name": "product_card",
        "description": "Full data card for one cigar by product_id: blend, prices, ratings, professional score and tasting note.",
        "parameters": {"type": "object", "properties": {
            "product_id": {"type": "number"}}, "required": ["product_id"]},
    }},
    {"type": "function", "function": {
        "name": "get_quotes",
        "description": ("What people actually say about a cigar, with sources: 'social' = store "
                        "shopper posts, 'professional' = Cigar Aficionado reviews, 'video' = "
                        "YouTube commentary (cited to channel). Use before describing how a "
                        "cigar smokes."),
        "parameters": {"type": "object", "properties": {
            "product_id": {"type": "number"},
            "product_name": {"type": "string",
                             "description": "needed for source='video' name matching"},
            "source": {"type": "string", "enum": ["social", "professional", "video", "all"]},
            "k": {"type": "integer", "description": "per source, max 8, default 4"}},
            "required": ["product_id", "source"]},
    }},
    {"type": "function", "function": {
        "name": "similar_cigars",
        "description": "Cigars most similar to a given product_id (semantic profile neighbors).",
        "parameters": {"type": "object", "properties": {
            "product_id": {"type": "number"},
            "k": {"type": "integer", "description": "max 8, default 5"}},
            "required": ["product_id"]},
    }},
]

_SEARCH_COLS = ("product_id, name, line_name, manufacturer, origin, wrapper, shape, strength, "
                "ring_gauge, single_price_min, star_avg, star_count, n_ca_reviews, "
                "ca_score_avg, n_social_posts")


def search_cigars(keywords=None, strength=None, origin=None, wrapper_contains=None,
                  shape=None, price_max=None, price_min=None, min_stars=None,
                  min_star_count=None, min_ca_score=None, sort="popularity", limit=8):
    where, params = ["1=1"], []
    # keywords are OR-scored (any hit qualifies, more hits rank higher): ANDing
    # flavor words mostly returns nothing and burns the agent's tool rounds
    kws = [k.lower() for k in (keywords or [])[:6]]
    hit = ("(CAST(contains(lower(name), ?) AS INT) + "
           "CAST(contains(lower(coalesce(description,'')), ?) AS INT) + "
           "CAST(contains(lower(coalesce(ca_tasting_note,'')), ?) AS INT))")
    if kws:
        score = " + ".join(hit for _ in kws)
        for k in kws:
            params += [k] * 3
        where.append(f"({score}) >= 1")
    for col, val, op in [("strength", strength, "contains"), ("origin", origin, "contains"),
                         ("wrapper", wrapper_contains, "contains"), ("shape", shape, "contains")]:
        if val:
            where.append(f"contains(lower(coalesce({col},'')), ?)")
            params.append(str(val).lower())
    for expr, val in [("single_price_min <= ?", price_max), ("single_price_min >= ?", price_min),
                      ("star_avg >= ?", min_stars), ("star_count >= ?", min_star_count),
                      ("ca_score_avg >= ?", min_ca_score)]:
        if val is not None:
            where.append(expr)
            params.append(val)
    order = _SEARCH_SORT.get(sort or "popularity", _SEARCH_SORT["popularity"])
    if kws:  # relevance first (keyword hits), then the requested sort
        order = f"({' + '.join(hit for _ in kws)}) DESC, {order}"
        params = params + [p for k in kws for p in [k] * 3]
    q = (f"SELECT {_SEARCH_COLS} FROM hub WHERE {' AND '.join(where)} "
         f"ORDER BY {order} LIMIT {min(int(limit or 8), 12)}")
    out = data.rows(q, params)
    return out if out else {"result": "no cigars match; relax filters or drop keywords"}


def product_card(product_id):
    return data.product_card(float(product_id)) or {"error": f"no product {product_id}"}


def get_quotes(product_id, source="all", product_name=None, k=4):
    k = min(int(k or 4), 8)
    pid = float(product_id)
    out = {}
    if source in ("social", "all"):
        out["social"] = data.social_quotes(pid, k)
    if source in ("professional", "all"):
        out["professional"] = data.ca_reviews(pid, k)
    if source in ("video", "all"):
        name = product_name or (data.product_card(pid) or {}).get("name") or ""
        out["video"] = data.commentary(name, k)
    if not any(out.values()):
        return {"result": "no commentary found for this cigar in any source"}
    return out


def similar_cigars(product_id, k=5):
    out = data.similar(float(product_id), min(int(k or 5), 8))
    return out if out else {"result": "no similar cigars found"}


_IMPL = {"search_cigars": search_cigars, "product_card": product_card,
         "get_quotes": get_quotes, "similar_cigars": similar_cigars}


def dispatch(name: str, args_json: str) -> str:
    try:
        args = json.loads(args_json or "{}")
        return data.to_json(_IMPL[name](**args))
    except Exception as e:
        return data.to_json({"error": f"{type(e).__name__}: {e}"})
