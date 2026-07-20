# ratings-ingest — Cigar Aficionado → MongoDB

Data-acquisition component for **Cigar Time**: ingests the full Cigar Aficionado cigar-ratings
catalog (~24k reviews) into MongoDB `cigar_aficionado.ratings`. Feeds the platform's ratings layer.

## Architecture
LangGraph spine — `seed → discover → crawl → reconcile → report` (`graph.py`). Idempotent &
resumable: **Mongo is the checkpoint**; `discover` only fetches ids not already terminal, so
re-running resumes exactly. `reconcile` is a hard completeness gate (every id terminal, else FAIL).

- `transports/http.py` — T1 cheap HTTP (browser UA). **Currently WAF-403 blocked site-wide.**
- `transports/browser.py` — T2 real Chromium (Playwright). Beats the fingerprint block, but the
  WAF **also rate-limits the browser at sustained volume** (see DESIGN.md / STATE.md). Needs the
  block-resistant driver (pacing + context rotation + backoff + loop-until-complete) — OPEN.
- `parsers/parser.py` — deterministic HTML→struct (grounded selectors). Missing fields → None, never faked.
- `schema.py` — Pydantic validation gate + classify(valid|quarantined).
- `store/mongo.py` — idempotent upsert keyed on CA rating id.

Terminal states: `valid` · `confirmed_404` · `quarantined`. **`blocked` is NON-terminal** (a WAF
block is not data) — retried on re-run, counts as MISSING in reconcile. Never false-complete.

## Run
```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/playwright install chromium    # or set PLAYWRIGHT_BROWSERS_PATH to a shared cache
CA_LO=1 CA_HI=27000 CA_POOL=4 .venv/bin/python graph.py     # resumable; re-run to continue
.venv/bin/python smoke.py                                   # 3-case end-to-end sanity
```

See `STATE.md` for live status and `DESIGN.md` for the full design + grounded site facts.
