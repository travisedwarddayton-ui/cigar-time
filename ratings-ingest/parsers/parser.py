"""Deterministic Cigar Aficionado ratings-detail parser.

Grounded in the live markup of /ratings/{id}/name/-- (M. Shanken CMS, server-rendered).
Selectors verified 2026-06-28 against ids 4097 (sparse) and 25000 (populated).

Contract: missing/empty fields return None. NEVER fabricate a value. The caller's
validator decides valid vs quarantined.
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Optional

from bs4 import BeautifulSoup

PARSER_VERSION = 1


def _txt(el) -> Optional[str]:
    if el is None:
        return None
    s = el.get_text(" ", strip=True)
    return s or None


def _detail(soup, label: str) -> Optional[str]:
    """Value following <strong class="cigar-detail_heading">LABEL:</strong> within its <p>."""
    for strong in soup.select("strong.cigar-detail_heading"):
        if strong.get_text(strip=True).rstrip(":").lower() == label.lower():
            # value is the strong tag's tail text inside the parent <p>
            parent = strong.parent
            if parent is None:
                return None
            val = parent.get_text(" ", strip=True)
            val = re.sub(rf"^{re.escape(label)}\s*:\s*", "", val, flags=re.I).strip()
            return val or None
    return None


def is_error_page(html: str) -> bool:
    return "'taxonomy' : 'Error Page'" in html or "Error Page" in html[:4000]


def parse_rating(html: str, rating_id: int, url: str) -> dict:
    """Return a struct dict (fields may be None). Caller validates."""
    soup = BeautifulSoup(html, "lxml")

    name = _txt(soup.select_one("div.cigar-detail_title h1"))

    # primary score = first attributes-item_score inside the detail header (NOT "More Reviews")
    score = None
    score_el = soup.select_one("div.cigar-detail_attributes .attributes-item_score")
    if score_el is None:  # fallback: very first scorebox on page
        score_el = soup.select_one(".attributes-item_score")
    if score_el:
        m = re.search(r"\d+", score_el.get_text())
        score = int(m.group()) if m else None

    gauge = None
    g = _txt(soup.select_one("strong.attributes-item_gauge"))
    if g and re.search(r"\d", g):
        gauge = int(re.search(r"\d+", g).group())

    price_raw = _detail(soup, "Price")
    price_usd = None
    if price_raw:
        m = re.search(r"[\d,]+\.?\d*", price_raw.replace(",", ""))
        if m:
            price_usd = float(m.group())

    issue_raw = _detail(soup, "Issue")
    publication, issue_date = None, None
    if issue_raw:
        parts = re.split(r"[–-]", issue_raw, maxsplit=1)
        publication = parts[0].strip() or None
        if len(parts) > 1:
            ds = parts[1].strip()
            for fmt in ("%b %d, %Y", "%B %d, %Y"):
                try:
                    issue_date = datetime.strptime(ds, fmt).date().isoformat()
                    break
                except ValueError:
                    continue
            if issue_date is None:
                issue_date = ds or None  # keep raw if unparseable, never drop

    return {
        "_id": rating_id,
        "url": url,
        "name": name,
        "vitola": _detail(soup, "Size"),
        "ring_gauge": gauge,
        "filler": _detail(soup, "Filler"),
        "binder": _detail(soup, "Binder"),
        "wrapper": _detail(soup, "Wrapper"),
        "country_origin": _detail(soup, "Country"),
        "price_usd": price_usd,
        "score": score,
        "tasting_note": _txt(soup.select_one("div.cigar-detail_tastingnote p")),
        "publication": publication,
        "issue_date": issue_date,
        "_parser_version": PARSER_VERSION,
    }
