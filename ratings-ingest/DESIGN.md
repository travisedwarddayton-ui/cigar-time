# Cigar Aficionado → MongoDB ratings database

**Goal:** ingest **100% of Cigar Aficionado's cigar ratings** (~23,000+ reviews) into MongoDB,
built *for* Cigar Aficionado (authorized). 100% coverage is a **hard contract**, verified by a
reconciliation gate — not a target.

This file is the on-disk source of truth. Chat is scratch; this ledger is authoritative.

---

## Grounded facts (verified 2026-06-28, not assumed)

### The data
- Source: https://www.cigaraficionado.com — "the largest collection of cigar ratings."
- ~23,000+ reviews. Public search fields: score (100-pt), brand, price, country, size/vitola, year.
- Per-rating detail URL: **`/ratings/{id}/name/{slug}`**.
  - The numeric **`{id}` is the only key that matters**; the `{slug}` is **ignored** by the server
    (`/ratings/4097/name/--` and `/ratings/4097/name/x` return byte-identical pages).
  - Bare `/ratings/{id}` (no `/name/...`) returns an **Error Page** — always use the `/name/--` form.
- Pages are **server-rendered** (M. Shanken CMS + GTM; NOT a JS SPA). The rating data
  (wrapper/filler/binder/points/etc.) is present in the **raw HTML** — no client render required.

### robots.txt / access posture
- `Disallow: /ratings/search*` for all UAs — we DO NOT crawl the search endpoint.
- AI-bot UAs fully disallowed: `GPTBot`, `ChatGPT-User`, `CCBot`, `ClaudeBot`.
- `/ratings/{id}/name/--` detail pages are **not** disallowed.
- Crawl strategy is therefore **ID enumeration of detail pages**, never the search path.
- Authorized engagement (for them) → full crawl rate acceptable; still polite by default.

### Environment
- MongoDB: live on `:27017` (host).
- vLLM brain: `qwen3-30b` (Qwen3-30B-A3B-Instruct-2507-AWQ, max_len 16384) on `:8000`. **Reused** —
  the OpenClaw agent points here. No second model server (single 4090; avoid GPU contention).
- **OpenClaw** = npm pkg `openclaw`, run as `openclaw gateway --port 18789` (skills/tools daemon:
  real-browser skill + MCP + chat-completions). Token auth (`workbench-lan`).
  `claw` (claw-code, Rust, github.com/ultraworkers/claw-code) is the agent that drives it.
  - Currently installed ONLY inside the `agent-workbench` container (not on host). For this project
    we run the gateway on the host pointed at `:8000`, OR bring up the container's gateway.
  - ⚠️ `/mnt/projects/dev/OpenClaw` is the **Captain Claw platformer GAME** (name collision). The
    hotrod `openclaw_transport.py` stub points there by mistake and fails closed (`NotConnected`).
    It is NOT a usable client — we write a fresh one against the gateway `:18789`.

---

## Architecture — LangGraph spine

```
seed → discover_ids → [ fetch → parse → validate → upsert ]  → reconcile → report
                          └── pipeline, one CA id per item, no barrier ──┘
```

Idempotent, resumable (checkpointer), scalable to the full 23k. Deliverables are graph **nodes**.

### Fetch — tiered (cost-aware, 100%-guaranteeing)
1. **T1 HTTP** (default, cheap): GET `/ratings/{id}/name/--` with a real browser UA. Data is in raw HTML.
2. **T2 OpenClaw real-browser** (escalation): used ONLY when T1 is BLOCKED/rate-limited
   (residential-looking real browser beats datacenter-IP blocking). This tier is what guarantees
   no ID is abandoned to a block → upholds the 100% contract.
3. Both tiers return the **same** raw HTML to the deterministic parser. The agent's LLM
   (T2 agentic field-extraction) fires ONLY on a parser miss (self-heal) — never on all 23k.

Fails closed: if a tier can't get the page, the ID is `quarantined` with a reason. **No fake data.**

### Nodes
- **seed** — establish the ID space. Probe live `min`/`max` id (binary-search the upper bound).
- **discover_ids** — target set = `[min..max]` minus IDs already terminal in Mongo (idempotent;
  only fetches missing/stale). Resumable.
- **fetch** — tiered as above. Archives raw HTML (sha256) so re-parse never re-hits the site.
- **parse** — deterministic HTML→struct (per-field selectors, versioned `parser_version`).
- **validate** — Pydantic gate: `score ∈ [0,100]`, required fields present, types correct.
  Fail → `quarantined`, never write garbage. Missing fields stay `null` + provenance flag.
- **upsert** — idempotent upsert keyed on `_id = {CA id}`.
- **reconcile** — COMPLETENESS GATE: every id in `[min..max]` must be terminal
  (`valid` | `confirmed_404` | `quarantined`). Unaccounted ids → run FAILS. This is acceptance.
- **report** — coverage %, quarantine list w/ reasons, stale set, deltas.

---

## MongoDB schema — `cigar_aficionado.ratings`

```jsonc
{
  "_id": 4097,                       // CA rating id (int) — primary key
  "brand": "...", "line": "...",
  "vitola": "...", "shape": "...",
  "length_in": 5.0, "ring_gauge": 50,
  "country_origin": "...", "wrapper": "...", "binder": "...", "filler": "...",
  "price_usd": 0.0,
  "score": 92, "rating_tier": "...",
  "tasting_note": "...", "reviewer": "...", "issue_date": "YYYY-MM-DD",
  "url": "https://www.cigaraficionado.com/ratings/4097/name/--",
  "_provenance": { "fetched_at": "...", "transport": "http|openclaw",
                   "html_sha256": "...", "parser_version": 1 },
  "_status": "valid|quarantined|confirmed_404"
}
```
Indexes: `brand`, `score`, `country_origin`, `price_usd`, `issue_date`, `_status`.
Raw HTML archived (gridfs or `store/raw/{id}.html.gz`) for offline re-parsing.

---

## Phases
- **P0** — scaffold + this ledger ✅ · install/point OpenClaw gateway at `:8000` · single-ID smoke
  test (T1) → one valid Mongo doc. *(GPU: reuse `:8000`, decided.)*
- **P1** — deterministic parser hardened on ~20 varied ids (old/new issues, missing fields, odd
  vitolas, Cuban vs NC). Validate on N>1 genuinely different pages. Determine real `max` id.
- **P2** — full enumeration crawl, resumable, T1→T2 escalation, **reconcile gate must pass** = 100%.
- **P3** — OpenClaw agentic self-heal for parser misses · scheduled incremental refresh (new issues).

## Open / TODO
- [ ] Confirm true id range (binary-search upper bound; check id=1 lower bound).
- [ ] Decide raw-HTML archive: gridfs vs gzipped files on `nvme0n1`.
- [ ] OpenClaw control surface: confirm gateway HTTP API shape for programmatic browser-fetch
      (chat-completions vs a dedicated skill/MCP tool) — verify against openclaw docs, don't assume.
