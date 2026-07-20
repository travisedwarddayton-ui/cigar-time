"""Embed product_hub docs -> Lance table `product_hub_vec` (product_id, doc, vector[4096]).

Model: qwen3-embedding-8b via vLLM :8002 (same Qwen3-Embedding-8B family as the corpus
vectors in `cigars`/`commentary_units`; doc texts embedded raw, no instruct prefix,
mirroring graphsync/embedder.py's composed-doc style).

GPU is chat-XOR-embed: we request embed mode via the swap service (:8098) and swap
back to chat when done. Idempotent + resumable: already-embedded product_ids are
skipped, batches append as they complete; if something else steals the card mid-run
we re-ensure embed a few times, then exit cleanly (rerun resumes).

Run:  /mnt/projects/Deathstar-Lakehouse/.venv/bin/python hub/embed_hub.py
"""
import json
import time
import urllib.request

import lance
import lancedb
import pyarrow as pa

LAKE = "/mnt/projects/Deathstar-Lakehouse/lance/Cigar"
SWAP = "http://127.0.0.1:8098"
EMBED = "http://127.0.0.1:8002/v1/embeddings"
MODEL = "qwen3-embedding-8b"
BATCH = 64
DIM = 4096
MAX_RECLAIMS = 3  # times we re-take the card if another service swaps it away


def _post(url, payload, timeout):
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def ensure_mode(mode):
    res = _post(f"{SWAP}/ensure", {"mode": mode}, timeout=600)
    if not res.get("ok"):
        raise RuntimeError(f"swap to {mode} failed: {res}")
    return res


def compose_doc(r):
    lines = [r["name"].strip()]
    if r["line_name"] and r["line_name"] not in r["name"]:
        lines.append(f"Line: {r['line_name']}.")
    if r["manufacturer"]:
        lines.append(f"Manufacturer: {r['manufacturer']}.")
    shape = [s for s in (r["shape"], r["length"] and f"{r['length']} long",
                         r["ring_gauge"] and f"{int(r['ring_gauge'])} ring gauge") if s]
    if shape:
        lines.append("Shape: " + ", ".join(shape) + ".")
    if r["origin"]:
        lines.append(f"Origin: {r['origin']}.")
    blend = [f"{lbl} {r[f]}" for f, lbl in
             (("wrapper", "wrapper"), ("binder", "binder"), ("filler", "filler")) if r[f]]
    if blend:
        lines.append("Blend: " + "; ".join(blend) + ".")
    if r["strength"]:
        lines.append(f"Strength: {r['strength']}.")
    if r["single_price_min"]:
        lines.append(f"Price: ${r['single_price_min']:.2f} per stick.")
    if r["star_count"] and r["star_count"] > 0:
        lines.append(f"Store rating {r['star_avg']:.1f}/5 from {int(r['star_count'])} ratings.")
    if r["ca_score_avg"]:
        lines.append(f"Cigar Aficionado score {r['ca_score_avg']:.0f} "
                     f"across {int(r['n_ca_reviews'])} reviews.")
    if r["ca_tasting_note"]:
        lines.append("Tasting notes: " + str(r["ca_tasting_note"]).strip()[:900])
    if r["description"]:
        lines.append(str(r["description"]).strip()[:900])
    return "\n".join(lines)


def main():
    hub = lance.dataset(f"{LAKE}/product_hub.lance").to_table().to_pylist()
    db = lancedb.connect(LAKE)
    schema = pa.schema([
        ("product_id", pa.float64()),
        ("doc", pa.string()),
        ("vector", pa.list_(pa.float32(), DIM)),
    ])
    if "product_hub_vec" in db.table_names(limit=200):
        tbl = db.open_table("product_hub_vec")
        done = {r["product_id"] for r in
                tbl.to_lance().to_table(columns=["product_id"]).to_pylist()}
    else:
        tbl = db.create_table("product_hub_vec", schema=schema)
        done = set()

    todo = [(r["product_id"], compose_doc(r)) for r in hub if r["product_id"] not in done]
    print(f"[embed] {len(hub)} products, {len(done)} done, {len(todo)} to embed", flush=True)
    if not todo:
        return

    ensure_mode("embed")
    reclaims = 0
    t0 = time.time()
    i = 0
    while i < len(todo):
        batch = todo[i:i + BATCH]
        try:
            res = _post(EMBED, {"model": MODEL, "input": [d for _, d in batch]}, timeout=300)
            vecs = [e["embedding"] for e in sorted(res["data"], key=lambda e: e["index"])]
        except Exception as e:
            reclaims += 1
            if reclaims > MAX_RECLAIMS:
                print(f"[embed] giving up after {MAX_RECLAIMS} reclaims ({e}); "
                      f"{i}/{len(todo)} embedded this run — rerun to resume", flush=True)
                return
            print(f"[embed] batch failed ({e}); re-ensuring embed mode "
                  f"(reclaim {reclaims}/{MAX_RECLAIMS})", flush=True)
            ensure_mode("embed")
            continue
        assert all(len(v) == DIM for v in vecs), "unexpected embedding dim"
        tbl.add(pa.table({
            "product_id": [p for p, _ in batch],
            "doc": [d for _, d in batch],
            "vector": pa.array(vecs, type=pa.list_(pa.float32(), DIM)),
        }, schema=schema))
        i += len(batch)
        if (i // BATCH) % 20 == 0:
            rate = i / max(time.time() - t0, 1)
            print(f"[embed] {i}/{len(todo)}  ({rate:.0f} docs/s, "
                  f"eta {(len(todo)-i)/max(rate,0.1):.0f}s)", flush=True)

    print(f"[embed] complete: {len(todo)} embedded in {time.time()-t0:.0f}s", flush=True)


if __name__ == "__main__":
    try:
        main()
    finally:
        print("[embed] restoring chat mode", flush=True)
        try:
            ensure_mode("chat")
            print("[embed] chat restored", flush=True)
        except Exception as e:
            print(f"[embed] WARNING could not restore chat mode: {e}", flush=True)
