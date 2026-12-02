#!/usr/bin/env python3
"""
V-12 vector set: N vectors x 1024 dims (default 1,000,000 -> ~4 GB float32), with metadata for hybrid filters.
Also writes 200 query vectors, exact top-10 ground truth (pure and hybrid) computed on the generated set.

  python generate_v12_vectors.py --n 1000000 --out vectors_full     # full V-12 (needs ~4 GB disk, ~8 GB RAM for ground truth chunks)
  python generate_v12_vectors.py --n 10000   --out vectors_sample   # small sample (shipped in this package)
"""
import argparse, json, os
import numpy as np, pandas as pd

ap = argparse.ArgumentParser()
ap.add_argument("--n", type=int, default=1_000_000)
ap.add_argument("--dim", type=int, default=1024)
ap.add_argument("--out", default="vectors_sample")
ap.add_argument("--seed", type=int, default=42)
a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)
rng = np.random.RandomState(a.seed)

SITES = ["Northgate", "Eastfield", "Southport", "Westmere", "Highridge", "Lakeview"]
MODELS = ["WX-200", "WH-60", "WT-10"]
SYSTEMS = ["Engine", "Hydraulics", "Avionics", "Landing Gear", "Fuel", "Flight Controls"]
DOCT = ["MANUAL", "TECH_NOTE", "BULLETIN", "SOP"]
K = 60
centers = rng.normal(size=(K, a.dim)).astype("float32")
centers /= np.linalg.norm(centers, axis=1, keepdims=True)

vec = np.lib.format.open_memmap(os.path.join(a.out, "vectors.npy"), mode="w+", dtype="float32", shape=(a.n, a.dim))
cl = rng.randint(0, K, a.n)
CH = 50_000
for s in range(0, a.n, CH):
    e = min(s + CH, a.n)
    v = centers[cl[s:e]] + 0.55 * rng.normal(size=(e - s, a.dim)).astype("float32") / np.sqrt(a.dim) * np.sqrt(a.dim) / 8
    v /= np.linalg.norm(v, axis=1, keepdims=True)
    vec[s:e] = v
vec.flush()

meta = pd.DataFrame({
    "vector_id": np.arange(a.n),
    "site": np.array(SITES)[cl % 6], "aircraft_model": np.array(MODELS)[(cl // 6 + rng.randint(0, 2, a.n)) % 3],
    "system": np.array(SYSTEMS)[rng.randint(0, 6, a.n)], "doc_type": np.array(DOCT)[rng.randint(0, 4, a.n)],
    "date": (pd.Timestamp("2025-01-01") + pd.to_timedelta(rng.randint(0, 670, a.n), unit="D")).astype(str)})
meta.to_csv(os.path.join(a.out, "vector_metadata.csv.gz"), index=False, compression="gzip")

qi = rng.choice(a.n, 200, replace=False)
q = np.asarray(vec[np.sort(qi)]) + 0.02 * rng.normal(size=(200, a.dim)).astype("float32")
q /= np.linalg.norm(q, axis=1, keepdims=True)
np.save(os.path.join(a.out, "queries.npy"), q.astype("float32"))

def topk(mask):
    best_s = np.full((200, 10), -2.0, dtype="float32"); best_i = np.zeros((200, 10), dtype=np.int64)
    for s in range(0, a.n, CH):
        e = min(s + CH, a.n); idx = np.arange(s, e)[mask[s:e]]
        if len(idx) == 0: continue
        sc = q @ np.asarray(vec[idx]).T
        allsc = np.hstack([best_s, sc]); allid = np.hstack([best_i, np.tile(idx, (200, 1))])
        o = np.argsort(-allsc, axis=1)[:, :10]
        best_s = np.take_along_axis(allsc, o, 1); best_i = np.take_along_axis(allid, o, 1)
    return best_i

gt = {"pure": topk(np.ones(a.n, bool)).tolist()}
hyb = []
for j in range(50):  # first 50 queries get a hybrid filter
    site, model = SITES[j % 6], MODELS[j % 3]
    m = ((meta.site == site) & (meta.aircraft_model == model)).values
    hyb.append(dict(query_index=j, filter=dict(site=site, aircraft_model=model), n_matching=int(m.sum())))
    if m.sum() >= 10:
        hyb[-1]["ground_truth"] = topk(m)[j].tolist()
json.dump(gt, open(os.path.join(a.out, "ground_truth_pure_top10.json"), "w"))
json.dump(hyb, open(os.path.join(a.out, "ground_truth_hybrid_top10.json"), "w"))
print("wrote", a.n, "vectors to", a.out)
