# CigarTime → Agentic Platform — Inventory & Ideas Ledger

Date: 2026-07-20. Decision recorded: **`neptune_products` is the base table** (user directive).
Data home: `/mnt/projects/Deathstar-Lakehouse/lance/Cigar` (70G, 33 tables, ONLY copy — never drop/purge).
Query env: `/mnt/projects/Deathstar-Lakehouse/.venv/bin/python`; SQL via `lakehouse.py Cigar "SELECT …"`.
Embeddings: Qwen3-Embedding-8B, 4096d fp32, copied verbatim (no re-embed). Query vectors MUST use the
same model via the 4090 embed service — GPU swap service :8098 serves chat OR embed, not both.

## 1. Data inventory (lakehouse `Cigar` db)

### Base spine (Neptune Cigar catalog, keyed on `product_id`)
| Table | Rows | Notes |
|---|---|---|
| **neptune_products** | 19,872 | BASE TABLE. name, line_id, description, canonical_url, image_url, full API doc JSON. **No vector column.** |
| neptune_product_attributes | 19,872 | manufacturer, origin, wrapper/binder/filler, shape, strength, length, ring_gauge… |
| neptune_product_prices | 19,872 | doc JSON: Neptune single/box min-max + partner prices |
| neptune_product_ratings | 19,872 | avg rating, count, 1–5 star histogram |
| neptune_product_images | 28,006 | kind, url, dims (files mirrored in catalog_images) |
| neptune_social_posts | 318,420 | user posts per product: text, action, location, likes, created_on |
| neptune_index | 19,872 | product_id ↔ line_id ↔ names |
| neptune_dimensions | 351 | controlled vocabulary (flavor wheel etc.) |
| holts_products | 572 | Holt's retailer catalog w/ prices, review counts |

### Editorial / community / media
| Table | Rows | Notes |
|---|---|---|
| ratings | 22,457 | Cigar Aficionado reviews: score, vitola, blend, price, tasting_note, issue_date |
| ca_product_match | 17,881 | CA ↔ Neptune crosswalk (embedding+token ER; partial coverage) |
| cigars | 13,730 | CA-derived master cigars, **4096d vectors** |
| cigar_name_map | 7,351 | mention → cigar_id resolution |
| commentary_units | 15,649 | YouTube commentary chunks per cigar, **4096d vectors**, video_id |
| youtube | 1,566 | full transcripts + stats; video_attribution (1,394) for citation |
| posts | 100,711 | forum posts (cigargeeks etc.); ca_post_comments |
| cigargeeks_pages | 39,299 | raw HTML archive (3.3G) |
| catalog_images | 46,757 (8.2G) | product image bytes |
| social_images | 323,981 (53G) | social post image bytes |

### Graphs (migrated from FalkorDB, as node/edge tables)
- graph_cigar_knowledge_nodes/edges — 126,560 / 347,794 (knowledge graph, node vectors)
- graph_cigarscanner_nodes/edges — 72,064 / 378,558 (Brand→Line→Product + vocab + flavor wheel)
- graph_cigar_nodes/edges — 31,381 / 93,720

### Ops
- meta (embedding contract), ops_sync_state (watermarks), ops_analytics_cache, src_files.
- `duckdb/Cigar.duckdb` catalog is **empty** — no derived views built yet.

## 2. App inventory

**/mnt/projects/dev/cigar-time** — mostly a design ledger, not an app. One commit (2026-06-28:
DESIGN.md + landing page + research dumps). Only runnable code: `ratings-ingest/` CA crawler
(~600 LOC LangGraph, T2 Playwright anti-WAF, 100%-coverage reconcile gate) — **uncommitted**, and
its only store (`store/mongo.py` → Mongo `cigar_aficionado.ratings`) is severed by the purge.
The MCP server, reflective graph, LLM loops, OAuth hosting in DESIGN.md are all unbuilt.

**Sibling repos (capability donors, all sourceless post-purge):**
- `cigar-aficionado-db` — WAF-beating tiered crawler + circuit breaker; taxonomy explosion
  (blend→Region/LeafType); grounded VLM→RAG band identification (honest NO-MATCH); master-doc
  builder; GPU swap embed service; webapp :8088. **holts/** subproject: aspect-level market-verdict
  engine (Flavor/Construction/Draw/Burn/Aroma/Value distilled from 12,930 reviews), retailer ER,
  product-copy generator — the clearest monetizable engine.
- `cigarscanner-db` — Neptune API contract (guest, X-Device-UUID); no-islands taxonomy graph
  builder; flavor_wheel.json; hybrid-embedding entity resolution; watermark scrubbing; raw
  `data/*.json` + image mirror on disk.
- `cubancigarwebsite` — dead/blocked, 0 pages captured; reusable IP-reputation crawl cadence only.
- `smoke-test-cigars` + `landing/` — SMOKE TEST brand landing (serialized QR band → provenance
  concept); email capture not wired.
- OpenClaw `cigardb` profile — browser-transport infra, boilerplate.

## 3. Known gaps / constraints
1. `neptune_products` has **no embeddings** — retrieval must go via `cigars`/`commentary_units`
   vectors + `ca_product_match`, or we embed the 19,872 product docs (one 4090 embed-mode batch).
2. CA↔Neptune crosswalk coverage is partial — ER improvement is a real workstream.
3. GPU is single: chat XOR embed via swap service :8098; agent loops must sequence retrieval.
4. **APOSTLES-ONLY box decree**: non-Apostles services are stopped/disabled on this box. Running a
   live CigarTime service needs an explicit exemption or another host.
5. Lakehouse is the only copy: platform code gets read-only lake access; new derived/agent tables
   only (append), never drop. Derived SQL views belong in `duckdb/Cigar.duckdb`.
6. All old apps hardcode Mongo/FalkorDB — repoint to lakehouse, don't resurrect Mongo.

## 4. Agentic platform ideas (ranked)

**A. Retailer Market-Verdict engine (monetize first).** Generalize holts/market_verdict.py over the
lakehouse: for any retailer's catalog, ER→product_id, then distill per-aspect market verdict from
CA ratings + 318k social posts + forum posts + YouTube commentary, with citations. Output:
teardown report + per-product page copy. Fits the standing $10k/mo teardown→subscription plan.
Agent shape: LangGraph pipeline (scrape catalog → ER → verdict → report), N>1 retailers.

**B. Cigar Concierge / Sommelier agent (consumer).** Chat agent (MCP connector and/or Telegram)
grounded in the hub: palate profile → recommendations with price, availability signal, flavor-wheel
radar, cited tasting notes and video commentary (video_attribution for YouTube credit). Uses
commentary_units + cigars vectors for retrieval; strict grounding gate (no invented tasting notes).

**C. Band/shelf scanner.** Photo → grounded VLM→RAG identification (reuse aficionado-db pipeline,
honest NO-MATCH) → product hub card. Wedge for the SMOKE TEST serialized-band provenance concept.

**D. Data-quality agent fleet.** Autonomous loops that raise the asset value: ER coverage expansion
(CA↔Neptune), name-map growth, social-image VLM captioning (53G untapped), price watchers via the
Neptune guest API, drift/watermark sync. Each an idempotent LangGraph writing append-only tables.

**E. Trend/insight publisher.** Periodic agent that mines social velocity (n_social_posts deltas,
post timestamps, likes) + new CA scores → "what's moving" briefs for YouTube/newsletter, with
attribution. Feeds the Cigar Time media motion.

## 5. PRODUCT DIRECTION (user, 2026-07-20)

The product is a **chat overlay**: the neptune_* product database, enriched with the commentary we
already have, fronted by an agent prompted as a **cigar expert**. Retailer/teardown ideas are
secondary motions on the same substrate.

Three layers:
1. **Product DB** — neptune_* spine → `product_hub` (BUILT 2026-07-20 as Lance table
   `Cigar/product_hub`, 19,872 rows; derived+regeneratable via scratchpad `build_hub.py`, to be
   moved into repo as `hub/build_hub.py`). Coverage: blend 19,501 · stars 16,673 · social 10,889 ·
   prices 5,965 · CA reviews 4,440.
2. **Enrichment** — CA tasting notes via ca_product_match; 318k social posts (quotes, keyed
   product_id); commentary_units/youtube (4096d vectors) for video commentary w/ attribution;
   catalog images.
3. **Chat overlay** — qwen3-30b as cigar expert with grounded tools (hub lookup, hybrid search,
   social/CA quote retrieval); hard grounding gate (no invented tasting notes); UI per qwen-webui
   pattern or Telegram.

Build log / notes:
- 2026-07-20 GO: `hub/embed_hub.py` (product_hub -> product_hub_vec, qwen3-embedding-8b :8002,
  resumable, restores chat mode) + `hub/build_neighbors.py` (top-12 cosine -> product_neighbors,
  CPU numpy) + `agent/` package (LangGraph expert loop, see agent/README.md). Runtime rule:
  chat-XOR-embed → no query-time embedding; semantic = precomputed neighbors, live search = SQL.
- 2026-07-20 DONE: 19,872 embedded (354s @56 docs/s); product_neighbors 238,464 rows; agent E2E
  tested live (palate rec + product assessment). First run exposed fabricated quotes → added
  deterministic grounding gate (verbatim-quote + attribution check, 2 rewrites then fail-closed
  sentence strip); verified it catches fakes and passes real quotes. Rung 2: HHEM NLI over
  unquoted claims.
- ⚠️ gpu-swap fragilities found 2026-07-20: (1) `model.sh embed`'s backgrounded subshell can
  inherit the service's subprocess pipes and never exit → /ensure hangs forever holding the lock
  (fixed by killing the orphan subshell PID; root fix = redirect subshell stdio or Popen w/
  start_new_session + DEVNULL in gpu_swap_service.py). (2) embed→chat swap can fail marginally
  (KV cache 2.25 vs 2.2 GiB free) because stop_gpu only waits for 18 GB free before relaunch —
  retry succeeds once VRAM fully drains. Also: gpu-swap.service systemd unit is DEAD; the live
  :8098 listener is an orphaned manual python3 (PID 4071975, up 2.5 days).
- `Cigar.duckdb` is READ-locked by `lakehouse_ui.py` (ATTACH READ_ONLY holds the file) — derived
  tables go to Lance instead; duckdb catalog views deferred.
- duckdb `.arrow()` returns a RecordBatchReader (stream) — use `fetch_arrow_table()` before
  passing to `lancedb.create_table` or you write fine but verify against an exhausted stream.

## 6. OPEN ITEMS (2026-07-20)

1. **Chat UI overlay** — blocked on user decision: Apostles-only-box exemption or another host.
2. **Hermes agent** — wire Cigar Time into the Hermes channel layer (operator+cron pattern per
   the Apostles Hermes revision; chat-native surface e.g. Telegram would follow the
   webhook-owns-channel model).
3. **HHEM NLI gate** — rung 2 of grounding: entailment-check unquoted claims (same model as the
   Apostles faithfulness gate; mind VRAM headroom on chat mode).
4. **gpu-swap root fix** — pipe-inheritance hang in model.sh embed path; marginal KV-cache retry;
   dead systemd unit vs orphaned live listener (PID 4071975).
5. **Git commit** — hub/ + agent/ + ledger uncommitted; repo has 1 commit from 2026-06-28.

## 7. Proposed build order (pre-pivot draft, still valid underneath)
1. **Hub layer**: DuckDB views over Lance joining the neptune_* spine + crosswalks into one
   `product_hub` (per product_id: identity, blend, prices, star histogram, CA score+notes,
   social stats, commentary refs, image keys). Pure additive SQL, no writes to Lance.
2. **Embed the base**: batch-embed 19,872 neptune product docs (embed mode) → new Lance table
   `neptune_products_vec` so the base table is directly searchable.
3. **MCP server** (`cigar-time`): tools = search_cigars (hybrid SQL+vector), get_product_hub,
   market_verdict, identify_band, price_lookup, cite_sources. This IS the platform contract;
   both Claude and local Qwen agents consume it.
4. **LangGraph agents** on top: concierge graph + verdict/teardown graph (idea A) first.
5. Deployment decision (host/port/exemption) before anything listens on this box.
