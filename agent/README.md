# Cigar Time — expert agent

LangGraph tool-loop agent: qwen3-30b (vLLM :8000, hermes tool parser) prompted as an
expert tobacconist, grounded in the lakehouse `Cigar` db via read-only tools.

```
data.py    read-only lakehouse access (product_hub + quotes + commentary + neighbors)
tools.py   OpenAI tool schemas + dispatch: search_cigars / product_card / get_quotes / similar_cigars
graph.py   LangGraph loop: expert -> tools -> expert -> GATE, hard round cap.
           The gate is deterministic (no LLM): every "quoted span" in the answer must
           exist verbatim (case/whitespace-normalized) in this turn's tool results, and
           source attributions ("shoppers say", CA, video) require that source to have
           been retrieved. Violations -> up to 2 feedback rewrites, then fail closed by
           stripping the ungroundable sentences. Rung 2 (not built): HHEM NLI gate over
           unquoted claims, same model the Apostles faithfulness gate uses.
chat.py    CLI: .venv/bin/python -m agent.chat "question"   (or no args for REPL)
```

Env: `.venv` (uv, py3.12): langgraph, openai, lancedb, pylance, duckdb, pyarrow.
Run from the repo root (`cd /mnt/projects/dev/cigar-time`).

Design constraints honored:
- Single 4090 is chat-XOR-embed (swap service :8098): no query-time embedding.
  Semantic similarity is precomputed (`hub/build_neighbors.py` -> `product_neighbors`);
  live search is SQL filters + keyword match, translated from palate language by the LLM.
- Lake is the only corpus copy: all access read-only; derived tables are additive.
- Grounding: the system prompt forbids describing any cigar from priors — flavor claims
  must cite tool results (shopper posts / Cigar Aficionado / video commentary w/ channel).

Data refresh chain: `hub/build_hub.py` -> `hub/embed_hub.py` (GPU embed mode) ->
`hub/build_neighbors.py`. All idempotent/resumable.
