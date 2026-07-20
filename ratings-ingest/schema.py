"""Shared validation schema + classifier for cigar ratings."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, field_validator


class Rating(BaseModel):
    """Validation gate. A 'valid' rating must have a name and an in-range score."""
    id: int
    name: str
    score: int
    vitola: Optional[str] = None
    ring_gauge: Optional[int] = None
    country_origin: Optional[str] = None
    price_usd: Optional[float] = None

    @field_validator("name")
    @classmethod
    def _name_nonempty(cls, v):
        if not v or not v.strip():
            raise ValueError("name is empty")
        return v

    @field_validator("score")
    @classmethod
    def _score_range(cls, v):
        if not (0 <= v <= 100):
            raise ValueError(f"score {v} out of [0,100]")
        return v


def classify(parsed: dict) -> tuple[str, Optional[str]]:
    """Return (status, reason). status in {valid, quarantined}."""
    try:
        Rating(
            id=parsed["_id"], name=parsed.get("name"), score=parsed.get("score"),
            vitola=parsed.get("vitola"), ring_gauge=parsed.get("ring_gauge"),
            country_origin=parsed.get("country_origin"), price_usd=parsed.get("price_usd"),
        )
        return "valid", None
    except Exception as e:
        msg = str(e).splitlines()[0] if str(e) else "validation failed"
        return "quarantined", msg
