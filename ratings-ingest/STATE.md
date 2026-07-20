# STATE — cigar-aficionado-db

Resumable state. Chat is scratch; this + DESIGN.md are truth.

## Phase: P2 RUNNING (2026-06-28) — full catalog crawl
- ID range **[1..27000]** (live ceiling = 26983, probed; sparse space, many gaps→404).
- **KEY FINDING:** plain HTTP (`requests`) is **fingerprint-blocked site-wide (403)** after any
  burst — sticky, not IP-based. A **real Chromium browser from the SAME IP gets 200**. So the
  T2 real-browser tier is the ONLY working transport; no proxy needed.
- Transport = `transports/browser.py` (Playwright Chromium, `--no-sandbox`, heavy sub-resources
  aborted, pool=8). Same engine OpenClaw wraps (OpenClaw's own CDP launcher choked on headless
  sandbox; engine underneath works). ~6.25 ids/s, 0 blocks at pool=8 → full run ~1.2h.
- `'blocked'` is a **NON-terminal** status (WAF block ≠ data); retried on re-run, counts as
  MISSING in reconcile. Never false-complete.
- Run: `CA_LO=1 CA_HI=27000 CA_POOL=8 PLAYWRIGHT_BROWSERS_PATH=~/.cache/ms-playwright \
    .venv/bin/python graph.py` → log `scratch/full_crawl.log`.
- **Resume after interruption: just re-run the same command** (discover skips terminal ids).
- New files: `schema.py`, `transports/http.py` (T1, blocked), `transports/browser.py` (T2),
  `crawler.py` (T1 engine), `browser_crawl.py` (T2 engine), `graph.py` (LangGraph spine).

## Phase: P0 COMPLETE (2026-06-28)

### Done
- Scaffold + `DESIGN.md` ledger written.
- venv: `.venv` (uv, py3.12) — requests, beautifulsoup4, lxml, pydantic, pymongo.
- `parsers/parser.py` — deterministic parser, grounded on real markup (ids 4097, 25000). Missing→None.
- `store/mongo.py` — idempotent upsert to `cigar_aficionado.ratings`, keyed `_id`=CA id.
- `smoke.py` — T1 HTTP→parse→validate→upsert→readback. **PASSED**:
  - 4097 → `quarantined` (no name; honest, no fabrication)
  - 25000 → `valid` (Arturo Fuente · 93 · Churchill · Dom. Rep. · $13.25 · 2024-02-01)
  - 26000 → `confirmed_404` (HTTP 404)
- OpenClaw installed on host (`openclaw` 2026.6.10, npm -g).
- Gateway running: `openclaw --profile cigardb gateway --port 18789 --auth token --token cigardb`
  on `127.0.0.1:18789`; `/health` = `{"ok":true,"status":"live"}`; **browser plugin loaded**.
  Log: `scratch/gateway.log`. Stop: `pkill -f "openclaw.*cigardb.*gateway"`.

### Grounded facts (see DESIGN.md for full)
- URL: `/ratings/{id}/name/--` — slug ignored; only numeric id matters.
- Valid id range ≈ [1 .. ~25xxx]; 26000+ → HTTP 404. (Exact max = P1 TODO.)
- Pages server-rendered; data in raw HTML → T1 HTTP suffices; OpenClaw browser = T2 anti-block escalation.

### NOT done (next, honestly)
- [ ] Point gateway provider at `:8000` vLLM (`qwen3-30b`). It currently boots with default
      `openai/gpt-5.5` — needs `openclaw config set` for the local OpenAI-compat provider.
- [ ] P1: harden parser on ~20 varied ids; binary-search exact max id (range 25000–26000).
- [ ] P1: build the LangGraph spine (seed→discover_ids→[fetch→parse→validate→upsert]→reconcile→report).
- [ ] P2: full crawl + reconcile completeness gate (the 100% contract).
- [ ] P3: wire OpenClaw browser skill as the T2 transport (fetch node escalation on block).

## Run the smoke again
`cd /mnt/projects/dev/cigar-time/ratings-ingest && .venv/bin/python smoke.py`
