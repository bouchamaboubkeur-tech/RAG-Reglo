"""
baseline.py
Dense-only retrieval baseline: embed chunks and questions with bge-m3,
rank by cosine similarity, measure Hit@k and MRR against gold_chunk_ids.

Input : data/chunks.jsonl, data/test_set_clean.csv
Output: data/baseline_results.md  (+ data/emb_dense.npz, a cache of chunk embeddings)

Run:  pip install sentence-transformers numpy
      python baseline.py
"""
import csv
import hashlib
import json
import sys
from pathlib import Path

if __package__ is None:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
from sentence_transformers import SentenceTransformer

from src.config import (
    BASELINE_REPORT_PATH as REPORT,
    CHUNKS_PATH as CHUNKS,
    EMB_CACHE_PATH as CACHE,
    EMBEDDER_MODEL,
    TEST_SET_PATH as TEST,
)
KS = (1, 3, 5, 10)

chunks = [json.loads(l) for l in open(CHUNKS, encoding="utf-8")]
ids = [c["chunk_id"] for c in chunks]
texts = [c["text_for_embedding"] for c in chunks]
key = hashlib.md5("\n".join(texts).encode("utf-8")).hexdigest()

model = SentenceTransformer(EMBEDDER_MODEL)

if CACHE.exists() and str(np.load(CACHE)["key"]) == key:
    E = np.load(CACHE)["emb"]
    print("chunk embeddings loaded from cache")
else:
    E = model.encode(texts, batch_size=16, normalize_embeddings=True, show_progress_bar=True)
    np.savez(CACHE, emb=E, key=key)

rows = list(csv.DictReader(open(TEST, encoding="utf-8", newline="")))
Q = model.encode([r["question"] for r in rows], normalize_embeddings=True)
S = Q @ E.T  # cosine similarity (vectors are normalized)

results, unanswerable, skipped = [], [], 0
for i, r in enumerate(rows):
    order = np.argsort(-S[i])
    ranked = [ids[j] for j in order]
    top1 = float(S[i][order[0]])
    gold = {g for g in r["gold_chunk_ids"].split(";") if g}
    if r["category"] == "unanswerable":
        unanswerable.append((r["q_id"], top1))
        continue
    if not gold:
        skipped += 1
        continue
    pos = [k + 1 for k, cid in enumerate(ranked) if cid in gold]
    rank = pos[0]
    results.append({
        "q_id": r["q_id"], "question": r["question"], "category": r["category"],
        "language": r["language"], "rank": rank, "gold": gold, "top1": top1,
        "found5": len([p for p in pos if p <= 5]) / len(gold),
        "top3": [(ranked[k], float(S[i][order[k]])) for k in range(3)],
    })


def agg(subset):
    n = len(subset)
    if n == 0:
        return None
    hits = {k: sum(x["rank"] <= k for x in subset) / n for k in KS}
    mrr = sum(1 / x["rank"] for x in subset) / n
    return n, hits, mrr


def table(title, groups):
    lines = [f"### {title}", "", "| group | n | " + " | ".join(f"Hit@{k}" for k in KS) + " | MRR |",
             "|---|---:|" + "---:|" * len(KS) + "---:|"]
    for name, sub in groups:
        a = agg(sub)
        if a:
            n, hits, mrr = a
            lines.append(f"| {name} | {n} | " + " | ".join(f"{hits[k]:.2f}" for k in KS) + f" | {mrr:.3f} |")
    return lines + [""]


L = ["# Baseline results (dense only, bge-m3)", "",
     f"Chunks: {len(chunks)}. Scored questions: {len(results)}. "
     f"Unanswerable: {len(unanswerable)}. Skipped (no gold chunk): {skipped}.", "",
     "Hit@k = share of questions with at least one gold chunk in the top k. "
     "MRR = average of 1/rank of the first gold chunk.", ""]
L += table("Overall", [("all", results)])
cats = sorted({x["category"] for x in results})
L += table("By category", [(c, [x for x in results if x["category"] == c]) for c in cats])
langs = sorted({x["language"] for x in results})
L += table("By language", [(g, [x for x in results if x["language"] == g]) for g in langs])

fails = [x for x in results if x["rank"] > 5]
L += [f"### Misses (gold chunk not in top 5): {len(fails)}", ""]
for x in fails:
    L.append(f"- **{x['q_id']}** ({x['category']}, {x['language']}) rank {x['rank']}: "
             f"{x['question'][:90]}")
    L.append(f"  - gold: {', '.join(sorted(x['gold']))[:80]}")
    L.append("  - top 3: " + ", ".join(f"{c} ({s:.2f})" for c, s in x["top3"]))
L.append("")

if unanswerable:
    ans = [x["top1"] for x in results]
    L += ["### Top-1 similarity (for a later 'I don't know' threshold)", "",
          f"- answerable questions: min {min(ans):.2f}, median {float(np.median(ans)):.2f}, max {max(ans):.2f}",
          "- unanswerable: " + ", ".join(f"{q} {s:.2f}" for q, s in unanswerable), ""]

REPORT.write_text("\n".join(L) + "\n", encoding="utf-8")
print(f"report -> {REPORT}")
a = agg(results)
if a:
    n, hits, mrr = a
    print(f"n={n}  " + "  ".join(f"Hit@{k}={hits[k]:.2f}" for k in KS) + f"  MRR={mrr:.3f}")
