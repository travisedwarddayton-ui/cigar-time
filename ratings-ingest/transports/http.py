"""T1 HTTP transport — cheap browser-UA GET with retry/backoff.

Returns (url, status_code, html). 404 is terminal (no such rating) and not retried.
Transient failures (timeout, conn error, 429/5xx) are retried with backoff; on
exhaustion returns status_code=-1 so the caller quarantines (fail closed, never fake).
"""
from __future__ import annotations

import random
import time

import requests

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124 Safari/537.36")
BASE = "https://www.cigaraficionado.com/ratings/{id}/name/--"
RETRY_STATUS = {429, 500, 502, 503, 504}


def make_session() -> requests.Session:
    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
    return s


def fetch_t1(session: requests.Session, rating_id: int, *, max_retries: int = 4,
             jitter: tuple[float, float] = (0.05, 0.15)) -> tuple[str, int, str]:
    url = BASE.format(id=rating_id)
    delay = 1.0
    for attempt in range(max_retries):
        try:
            time.sleep(random.uniform(*jitter))  # polite jitter
            r = session.get(url, timeout=20)
            if r.status_code in RETRY_STATUS:
                time.sleep(delay); delay = min(delay * 2, 30)
                continue
            return url, r.status_code, r.text
        except (requests.Timeout, requests.ConnectionError):
            time.sleep(delay); delay = min(delay * 2, 30)
    return url, -1, ""  # exhausted → caller quarantines
