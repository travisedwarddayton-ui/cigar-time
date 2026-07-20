"""Precompute semantic neighbors from product_hub_vec -> Lance `product_neighbors`.

Runtime is chat-XOR-embed on the 4090, so the agent cannot embed queries live;
instead similar_cigars() reads these precomputed top-K cosine neighbors.
CPU numpy chunked matmul (20k x 4096 fp32 ~ 330MB) — no torch, no GPU needed.

Run after embed_hub.py:  /mnt/projects/Deathstar-Lakehouse/.venv/bin/python hub/build_neighbors.py
"""
import lance
import lancedb
import numpy as np
import pyarrow as pa

LAKE = "/mnt/projects/Deathstar-Lakehouse/lance/Cigar"
K = 12
CHUNK = 1024

t = lance.dataset(f"{LAKE}/product_hub_vec.lance").to_table(columns=["product_id", "vector"])
ids = np.array(t.column("product_id").to_pylist())
V = np.asarray(t.column("vector").to_pylist(), dtype=np.float32)
V /= np.linalg.norm(V, axis=1, keepdims=True).clip(min=1e-8)
print(f"[neighbors] {len(ids)} vectors, dim {V.shape[1]}")

rows = {"product_id": [], "neighbor_id": [], "rank": [], "sim": []}
for s in range(0, len(ids), CHUNK):
    sims = V[s:s + CHUNK] @ V.T
    for j in range(sims.shape[0]):
        sims[j, s + j] = -1.0  # drop self
    top = np.argpartition(-sims, K, axis=1)[:, :K]
    for j in range(sims.shape[0]):
        order = top[j][np.argsort(-sims[j, top[j]])]
        rows["product_id"] += [float(ids[s + j])] * K
        rows["neighbor_id"] += [float(x) for x in ids[order]]
        rows["rank"] += list(range(1, K + 1))
        rows["sim"] += [float(x) for x in sims[j, order]]
    if (s // CHUNK) % 5 == 0:
        print(f"[neighbors] {s + sims.shape[0]}/{len(ids)}", flush=True)

db = lancedb.connect(LAKE)
db.create_table("product_neighbors", pa.table(rows), mode="overwrite")
print(f"[neighbors] wrote {len(rows['product_id'])} rows -> product_neighbors")
