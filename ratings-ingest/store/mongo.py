"""MongoDB store for cigar_aficionado.ratings — idempotent upsert keyed on _id (CA rating id)."""
from __future__ import annotations

import os
from datetime import datetime, timezone

from pymongo import MongoClient

MONGO_URI = os.environ.get("MONGO_URI", "mongodb://127.0.0.1:27017")
DB_NAME = "cigar_aficionado"
COLL = "ratings"


def get_collection():
    cli = MongoClient(MONGO_URI, serverSelectionTimeoutMS=4000)
    coll = cli[DB_NAME][COLL]
    for f in ("brand", "score", "country_origin", "price_usd", "issue_date", "_status"):
        coll.create_index(f)
    return coll


def upsert_rating(coll, doc: dict, status: str, transport: str, html_sha256: str | None):
    doc = dict(doc)
    doc["_status"] = status
    doc["_provenance"] = {
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "transport": transport,
        "html_sha256": html_sha256,
        "parser_version": doc.pop("_parser_version", None),
    }
    coll.replace_one({"_id": doc["_id"]}, doc, upsert=True)
    return doc
