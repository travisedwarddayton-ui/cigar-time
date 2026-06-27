# Cigar Time — Design Ledger

> **Status:** design / pre-build. This file is the source of truth (chat is scratch).
> **One line:** A premium cigar brand whose real asset is *Cigar Time* — a reflective-thinking
> companion exposed as a Claude (and Grok/ChatGPT) connector, backed by LangGraph workflows +
> a FalkorDB reflective graph. The cigar is the ritual trigger and customer-acquisition wedge;
> the platform is the business.
> **Last updated by:** design session (see research outputs in §13).

---

## 1. Thesis (why this exists)

- At the **commodity layer there is no business** — anyone can rebrand white-label cigars
  (sourcing validated: Dominican Republic / INTERCIGAR is the easiest beginner path, see §13).
  Resellers and even end-customers can go direct, so price-competing on the stick is dead.
- **The moat is the digital layer**, not the leaf. The cigar is (a) a *ritual trigger* — lighting it
  opens a protected ~60–90 min reflective window — and (b) a *physical access token* (serialized
  band) that anchors a relationship a factory can't replicate.
- **The cigar transmits nothing.** The band is a passive ID (QR/NFC); the phone is the transmitter;
  the human palate/mind is the sensor. Every data point requires a deliberate human action → the
  product's core job is *making the scan/log/reflect worth doing*. This is an engagement problem,
  not a telemetry problem.
- **The platform is the company.** Cigar Time turns each session into compounding personal context
  (a reflective graph). The cigar is CAC + ritual; the graph + method are the defensible, compounding
  asset.

**Non-goal:** competing with OpenAI/Anthropic/xAI on model capability. We rent the model. Our value
is the *harness* (method + state + ritual binding), not the intelligence.

---

## 2. ICP — the IT / tech-professional cigar smoker (grounded, US data)

From verified research (§13, deep-research "IT cigar segment"):
- Premium cigar smokers: **affluent** (52.5% earn $75k+), **highly educated** (43–47.5% college+),
  **~97.7% male**, **bimodal age** (large 25–34 cohort + 55+ base).
- **Occasional ritual luxury:** ~**$8.67/stick**, **median 3 days/month**, only 6.9% daily.
  Spend is experience/occasion-driven, not volume. *(This is also the price ceiling for sourcing.)*
- The **data-tracking cigar-app category already exists and is tech-coded** — CigarTrakr (35+ fields,
  literal "GitHub-style heatmap"), Boxpressd (per-third tasting logs, 1–100 ratings). This *validates*
  demand for the data layer **and** means logging alone is table-stakes. **Our wedge vs. them:** they
  are manual logging apps; we make the *band the identity* (serialized provenance) and the *companion*
  the reason to return.
- **Reach:** paid ads are banned for tobacco (Meta/Google/YouTube/IG). GTM is owned + community-led:
  email/loyalty/referral, herfs/events, and named forums — **r/cigars, Cigar Asylum, BOTL,
  Friends of el Habano (FOH), Cigar Geeks**.
- **Honesty flag:** all demographics are US federal-survey data; the "tech sub-segment" is a *reasoned
  inference* from income/education/age, **not** directly measured. Solid enough to build on; not to
  claim as proven.

---

## 3. The need & the method

**Need (from ICP + user):** a protected window to *reflect / think laterally / create* — work-related or
not. The enemy is (a) the phone/doomscroll hijacking the ritual and (b) generic AI that "helps" by
*converging* and closing the thread, which kills the reflection just as effectively.

**Method = a divergence engine, not a convergence machine.**
- **Default = Mirror** (mostly listens, asks one generative question, deepens — does not resolve).
- **Opt-in = Provocateur** (lateral connections across distant domains, reframes, "what if the opposite").
- **Light structure, not a rigid state machine.** The cigar loosely paces the session; the defining
  property is the AI's *stance* (expand, connect, don't close), surfaced via an MCP prompt (§6).
- **State** = a **commonplace book**, not a decision journal — only cigar-time reflections; high-signal
  because ritual-curated. Over time it mirrors back recurring themes.

> Design tension to test (from research): high-**interactivity** incubation beat passive time
> (44% vs 15% solve-rate). Implies the tool should occasionally prompt *re-manipulation* of a parked
> thread, not purely leave it alone. Provocateur mode may serve this — but provocation risks disrupting
> the incubation state it's meant to protect. **Validate before hard-coding cadence.**

---

## 4. Architecture

```
        Claude (host — on the user's phone / desktop / web)
   Grok / ChatGPT (alt hosts)        OpenClaw (actuation + heartbeat)
                 │  calls MCP tools / runs MCP prompt        │
                 ▼                                           │
        ┌──────────────────────────────────────────┐        │
        │   "Cigar Time"  =  remote MCP server       │◄───────┘
        │   (public HTTPS · OAuth · SSE/StreamableHTTP)
        └──────────────┬─────────────────────────────┘
                       │
        ┌──────────────┴───────────────┐
        │ LangGraph workflows = VERBS   │   (the methods behind each MCP tool)
        │   retrieve-context · extract→ │
        │   structure→embed→link ·      │
        │   link-calendar · synthesize  │
        └──────────────┬───────────────┘
                       │ read/write
        ┌──────────────┴───────────────┐
        │ FalkorDB = NOUNS  +  Qwen-4096 embeddings (entry points)
        │   Spark · Theme · Question · Project/Person · Event/Action
        └──────────────────────────────┘
```

Pattern reuse: **graph = noun layer, LangGraph = verb layer** (same split as incose). Vector = "find
relevant", graph = "how it connects" (hybrid retrieval).

**Division of labor**
- **Cigar Time MCP server** = the *interface* the host model calls. Stateless surface over the brain.
- **LangGraph** = genuine generate→reflect→capture loops behind each tool (not single LLM calls).
- **FalkorDB + Qwen-4096** = the compounding reflective graph (the moat).
- **OpenClaw** = hands + clock: calendar read/write, and the **heartbeat scheduler** (default 30 min,
  reads a checklist, can message unprompted) = the Kolb-loop *resurfacing* mechanic.

---

## 5. The reflective graph (FalkorDB schema — draft)

Nodes:
- `Spark`    — distilled insight/idea from a session (embedded, Qwen-4096)
- `Theme`    — recurring preoccupation (emerges across sessions)
- `Question` — open thread, unresolved
- `Project` / `Person` — entities reflections orbit
- `Event` / `Action` — pulled FROM the calendar (the loop-closure node type)
- `Session`  — one cigar-time window (timestamp, vitola/burn length if scanned)

Edges (carry meaning, not just `SAID`):
- `(Spark)-[:REVISITS]->(Theme)`
- `(Spark)-[:LINKED_TO]->(Event)`
- `(Question)-[:STILL_OPEN_SINCE {date}]->()`
- `(Theme)-[:RECURRED {count}]->()`
- `(Spark)-[:CAPTURED_IN]->(Session)`

Raw transcript stored as an attached blob for provenance; **embeddings are on distilled
Spark/Theme/Question nodes, not raw transcripts** (precision on resurfacing).

---

## 6. Cigar Time MCP contract (the connector surface)

**Tools** (host model calls these mid-conversation):
- `recall_relevant(query)` → nearest Sparks/Themes (hybrid: semantic + temporal + relational)
- `surface_open_threads()` → open `Question`s + Themes due to recur + near-term calendar Events
- `store_reflection(text)` → runs extract→structure→embed→link LangGraph; returns what was captured
- `link_to_calendar(spark_id, when)` → creates `Event` node + edge (loop-closure; via OpenClaw/MCP-calendar)

**Prompt** (MCP servers can serve prompts, not just tools):
- `begin_cigar_time` → sets the **divergent mirror/provocateur stance** for the session
  (expand, connect across domains, don't resolve unless asked; default mirror, provocateur on request).
  This is how the *method* rides through a host model we don't control.

**Honest boundary:** as a connector, **the host model (Claude/Grok) leads the conversation.** Cigar Time
reliably supplies **memory + retrieval + calendar loop** (tools) and *biases* the stance (prompt), but does
**not** fully enforce the divergent method. Full method control needs OpenClaw or a thin first-party surface.

---

## 7. LangGraph workflows (verbs behind the tools)

Session graph (loose): `scan/start → retrieve-context → reflective-loop(mirror|provocateur) →
extract-sparks → write-graph → link-calendar → synthesize`. Idempotent, resumable. Each MCP tool maps to
a sub-graph, not a single call (per genuine-decomposition rule).

Key node — **extract→structure→embed→link** (the load-bearing write path): distill a session into
Spark/Theme/Question nodes, embed at the right granularity (Qwen-4096), link into the graph, keep raw
transcript as blob.

---

## 8. Distribution / integration paths (verified)

- **Claude (incl. phone):** custom connectors via **remote MCP** are supported on Claude mobile (iOS/
  Android), Claude.ai, Desktop, Cowork. **Config is added on the Claude.ai website and syncs to mobile**
  (no add-connector UI in the phone app). Free=1 connector; Pro/Max/Team/Enterprise more. Anthropic
  connects **from their cloud** → server must be public-internet reachable; optional OAuth Client ID/Secret.
- **Grok:** Remote MCP (Grok 4.3) + "Bring Your Own MCP" at grok.com/connectors. **Streamable HTTP/SSE
  only — no stdio.**
- **API / OpenClaw:** Claude API consumes MCP via `mcp_servers` + `mcp_toolset` (beta); OpenClaw via skill.

**Hosting requirements (consequence for local-first 4090 setup):**
- Public **HTTPS endpoint** (Cloudflare Tunnel or similar) reachable from host clouds. Graph stays local;
  only the MCP surface is exposed.
- **OAuth** for multi-tenancy — each user's reflections isolated.
- Transport: **target Streamable HTTP** (a single route handling 3 HTTP methods). SSE was deprecated
  in the March 2025 MCP spec and is being dropped; Grok still accepts SSE, but the Claude directory
  wants Streamable HTTP — build Streamable HTTP for broadest compatibility.

**Listing in the Claude Connectors Directory (public list) — verified process:**
- Submitted via the **submission portal inside Claude.ai org admin settings** → needs a **Team or
  Enterprise** org (not individual plans); only **Owner / Primary owner** can submit. Remote MCP uses
  the "MCP directory submission" form.
- Requirements: public **HTTPS Streamable HTTP** endpoint; **OAuth 2.0** (certs from recognized CAs) for
  authenticated services; **every tool annotated** with `readOnlyHint`/`destructiveHint` + `title`
  (missing annotations ≈30% of rejections); **public privacy policy URL** (missing = immediate reject);
  a **reviewer test account with sample data**; **≥3 working example prompts**; docs covering use cases,
  prerequisites, and read/write disclosure; verified support contact. Must also pass the **Anthropic
  Software Directory Policy** (verify it doesn't trip on tobacco adjacency — Cigar Time is a reflection
  tool, not a tobacco seller, so likely fine, but confirm).
- Timeline: not published; community reports **2 weeks – several months**.
- **Not required to operate.** Self-added custom connector works for the user + anyone given the URL.
  Directory = discovery/distribution; pursue *after* validation.

---

## 9. Physical layer (band → platform)

- Band carries a **serialized QR** (free) or **NFC** (~cents) — a unique ID, passive, not telemetry.
- Scan = ritual trigger; can deep-link to open the host app / start a Cigar Time session.
- MVP = printed QR → one page (provenance + tasting ritual + register). NFC/serialized auth = phase 2.

**QR → join Cigar Time onboarding flow (verified):**
- Claude supports an **"Add to Claude" one-click deep link** → opens claude.ai with the connector
  *pre-filled*; user **confirms + OAuth** once, then it syncs across their clients. **Not zero-tap by
  design** (consent + auth required); emerging standard, occasionally finicky → always provide a manual
  fallback (raw MCP URL + Settings→Connectors→Add custom connector→paste).
- Plan gate: custom connectors need an eligible plan (Free=1; Pro/Max/Team/Enterprise).
- **Robust pattern:** QR points at a **short landing page we control** (not the raw deep link), which
  shows the Add-to-Claude button + manual fallback + age-gate + plan note, and routes
  app-vs-web and first-scan(join)-vs-returning(open Claude to start a session). Lets us fix routing
  without reprinting bands.

---

## 9B. Knowledge layer — the cigar corpus Claude narrates FROM (verified)

> Two distinct databases behind the same Cigar Time MCP server:
> - **Personal reflective graph** (per-user Sparks/Themes — §5; the moat)
> - **Knowledge corpus** (shared cigar facts/provenance — this section; makes "the band is an API →
>   provenance" real and lets Claude narrate accurately).

**The hard legal line (shapes everything):**
- **Facts are free** — wrapper/binder/filler, origin, ring gauge, size, strength are *uncopyrightable
  facts* (Feist v. Rural; 17 U.S.C. §102(b)). Individual specs can be scraped and re-served.
- **Expression is not** — review *prose* and rating *scores* are protected. Republishing whole passages
  is not fair use (AP v. Meltwater); minimal *transformative* excerpts can be (Authors Guild v. Google);
  an LLM reproducing verbatim risks infringement (NYT v. OpenAI). → reviews = **live-fetch + cite +
  minimal snippet, never wholesale.**
- An original **selection/arrangement** of facts gets *thin* compilation copyright → don't clone a whole
  curated structure; assemble our own from atomic facts.
- CFAA/ToS barriers to scraping *public* data are weakened (hiQ v. LinkedIn 2022; X Corp. v. Bright Data
  2024) **but not nullified** — contract/tort claims survive, it's jurisdiction-dependent (US CFAA vs
  EU GDPR/Data Act), and robots.txt/ToS must be re-checked per target. *Research, not legal advice —
  verify with counsel before ingesting.*

**Source tiering (cited):**
| Source | Size (live read, drifts) | Use | Why |
|---|---|---|---|
| **Famous Smoke Shop** | ~10,043 SKUs, structured facets (strength/vitola/origin/wrapper/flavor/pkg/hand-machine) | **INGEST (seed #1)** | Biggest verified machine-readable *spec* source; specs = facts |
| **Cigars International** (sister to Famous) / **JR Cigars** | JR = A-Z index, specs on detail pages (higher scrape cost), no total | **INGEST (seed #2, cross-validate)** | Second factual source for dedup/coverage |
| **Cigar Aficionado "Cigar Search"** | ~23,000 blind-rated reviews since 1992; web-UI only, **no API/bulk export** | **LIVE-FETCH + CITE** | Authoritative ratings, but copyrighted scores/prose |
| **halfwheel** | ~2,000+ reviews, deep brand/country/type taxonomy, ~2012–2026 | **LIVE-FETCH + CITE** | Deep analysis; copyrighted prose |
| **Elite Cigar Library** | self-claims **56,622** records (unverified) | **SPOT-CHECK ONLY** | Unverified self-report; schema uncertain |
| Wikidata / Wikipedia "List of cigar brands" | brand-level metadata only (no specs/ratings) | minor / free-and-clear | Thin |
| RapidAPI DaThresh / Product Hunt "Cigar API" | size & provenance undisclosed | **AVOID** | Unverifiable |
| **Cuban Cigar Website** (cubancigarwebsite.com) | **UNVERIFIED** — no claim survived | TBD — verify (Q9) | Likely strong for Cuban marcas/vitolas; confirm coverage + ToS |

**Architecture takeaway (hybrid, confirmed):** *ingest the facts* (retailer spec catalogs → graph nodes),
*live-fetch + cite the ratings/prose* (CA, halfwheel) at answer time via Claude's `web_fetch`. The
copyrighted layer is exactly the layer you don't host — Claude pulls it live with citation. Add a
`knowledge_lookup(cigar)` MCP tool over the ingested facts; let the host model's web tools cover ratings.

**Honesty flags:** SKU/review counts are live reads and drift; "10,043" counts listings (boxes/singles/
samplers), not unique blends — de-dup on ingest. Legal posture is U.S.-centric and partly unsettled.

---

## 10. Framework foundations — GROUNDED vs PRACTITIONER (integrity-critical)

Per "ground or research, never invent": label everything honestly in any user-facing material.

**A. Empirically grounded (cite-able):**
- **Default Mode Network** — Raichle 2001 (PNAS), Gusnard 2001 (PNAS), Raichle 2015 (Annu Rev Neurosci).
  Foundational, among the most-replicated findings in cog-neuro. Self-referential + memory associations.
- **Incubation** — Sio & Ormerod 2009 (Psych Bulletin 135(1):94–120): real, significant effect
  (median 0.26), **strongest for open-ended divergent/creative problems** — our exact use case.
  + interactivity study (PMC6994426): 2-week gap, high-interactivity 44% vs 15% solve.
- **Nuance:** creativity ≠ pure daydreaming — DMN + executive control network *couple*
  (Beaty 2015/2016/2018): generation then evaluation. *Caveat:* correlational fMRI, small N, and a
  **2025 critique** ("Occam's razor misapplied", Curr Opin Behav Sci) — strong design heuristic, not
  settled mechanism.

**B. Design metaphors only — measurement-weak, do NOT score users:**
- **Divergent vs convergent thinking** (Guilford lineage): TTCT verbal vs figural correlate r=.06.
  Use the generate/evaluate *distinction* as a design concept; don't claim a "creativity score."
- **Kolb's experiential cycle** (CE→RO→AC→AE): instrument conflates separable constructs
  (De Ciantis & Kirton 1996). Useful pedagogical/UX *shape*; not a measurement.

**C. Ungrounded in research so far — treat as PRACTITIONER frameworks, do not present as validated:**
- Carl **Rogers** reflective listening (the "mirror")
- Nancy **Kline** Thinking Environment ("quality of attention = quality of thinking")
- **Socratic** method / **de Bono** lateral-thinking provocation (the "provocateur")
- **Schön** reflection-in/on-action (the basis for loop-closure)
- **McAdams** narrative identity (commonplace book → life-story over time)
- → These power the *method and the calendar loop*, but were **not** grounded by the deep-research batch.
  **TODO: dedicated research pass before any "evidence-based" claim.**

**D. Open empirical question for our core feature:** no verified claim tests whether **closing reflection
back to action (the calendar loop)** causally improves outcomes (Schön/Kolb premise). Build it as
design-rationale, **not** as a proven mechanism.

---

## 11. Hard constraints / non-goals

- No faked "live" behavior; honest "not connected" states only (NO SIMULATIONS).
- General method — domain specifics in data, not hardcoded branches (NO OVERFITTING).
- LangGraph-first; genuine generate→reflect→capture loops, not routers of single calls.
- Tobacco = real regulated product: age-gate, excise/import gates are real (import side per destination
  country, not yet researched for the target market — see Q5).
- Keep the personal **printed whisky-cigar build** separate (non-commercial engineering project).

---

## 12. Open questions / TODO

- **Q1 (method):** pin the mirror↔provocateur dial + the exact `begin_cigar_time` prompt with the user.
- **Q2 (MCP schema):** finalize the 4 tool JSON schemas + prompt.
- **Q3 (frameworks):** dedicated research to ground (or honestly demote) Rogers/Kline/Socratic/de Bono/
  Schön/McAdams.
- **Q4 (loop-closure):** does action-closure causally help? design-rationale only until tested.
- **Q5 (import):** research destination-country tobacco import/excise/licensing (which market?).
- **Q6 (directory):** RESOLVED (process in §8) — needs Team/Enterprise org, OAuth, privacy policy,
  annotated tools, reviewer test account, ≥3 example prompts. Pursue post-validation; verify against
  the Software Directory Policy for tobacco adjacency.
- **Q7 (hosting):** Cloudflare Tunnel + OAuth design for exposing local 4090 brain as public MCP.
- **Q8 (brand):** brand name still open ("Smoke Test" is a placeholder on the landing page).
- **Q9 (knowledge source):** verify Cuban Cigar Website coverage + ToS (central to structured Cuban
  data, but no research claim survived); confirm per-target robots.txt/ToS before scraping Famous/CI/JR;
  de-dup retailer SKUs → unique blends; check any licensing/partnership path for CA/halfwheel ratings.

---

## 13. Pointers / provenance

- Landing page (placeholder brand "SMOKE TEST"): `/mnt/projects/dev/smoke-test-cigars/index.html`
  (served via `python3 -m http.server 8042`).
- Research outputs (cited, this session, under tasks/):
  - Cigar sourcing (DR/INTERCIGAR): `wo5i6zwwr.output`
  - IT-cigar segment ICP: `wa1tnxg25.output`
  - Psych/cognitive frameworks: `w1tidx8zl.output`
- OpenClaw verified: openclaw.ai, Milvus complete-guide, getopenclaw.ai calendar guide (local-first,
  MIT, heartbeat scheduler, calendar read/write via skills).
- Sourcing caveat: foreign factory MOQ/price unpublished — confirm via direct INTERCIGAR/Cremo quote
  before committing budget.
