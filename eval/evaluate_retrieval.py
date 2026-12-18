"""
baseline.py
Dense-only retrieval baseline: embed chunks and questions with bge-m3,
rank by cosine similarity, measure Hit@k and MRR against gold_chunk_ids.

Input : data/chunks.jsonl, data/test_set_clean.csv
Output: data/baseline_results.md  (+ data/emb_dense.npz, a cache of chunk embeddings)

Run:  pip install sentence-transformers numpy
      python baseline.py

E3: add --rerank to compare dense vs dense+rerank side by side.
    python evaluate_retrieval.py --rerank
The rerank report is written to eval/rerank_results.md, not baseline_results.md.
"""
import argparse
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
    N_RERANK_CANDIDATES,
    RERANK_REPORT_PATH,
    TEST_SET_PATH as TEST,
)
KS = (1, 3, 5, 10)

args = argparse.ArgumentParser()
args.add_argument("--rerank", action="store_true",
                  help="compare dense and dense+rerank, write eval/rerank_results.md")
args = args.parse_args()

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

if args.rerank:
    del model
    import torch
    if torch.cuda.is_available():
        torch.cuda.empty_cache()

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

if not args.rerank:
    REPORT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"report -> {REPORT}")
    a = agg(results)
    if a:
        n, hits, mrr = a
        print(f"n={n}  " + "  ".join(f"Hit@{k}={hits[k]:.2f}" for k in KS) + f"  MRR={mrr:.3f}")


# ---------- E3: dense vs dense+rerank ----------

def _metrics(subset, rank_key):
    n = len(subset)
    if n == 0:
        return None
    hits = {}
    for k in KS:
        hits[k] = sum(
            1 for x in subset
            if x[rank_key] is not None and x[rank_key] <= k
        ) / n
    mrr = sum(
        (1 / x[rank_key]) for x in subset
        if x[rank_key] is not None
    ) / n
    return n, hits, mrr


def _side_table(title, groups):
    lines = [
        f"### {title}", "",
        "| group | n | dense Hit@1 | dense Hit@3 | dense Hit@5 | dense Hit@10 | dense MRR | "
        "rerank Hit@1 | rerank Hit@3 | rerank Hit@5 | rerank Hit@10 | rerank MRR |",
        "|---|---:|" + "---:|" * 11,
    ]
    for name, sub in groups:
        d = _metrics(sub, "dense_rank")
        r = _metrics(sub, "rerank_rank")
        if d and r:
            n = d[0]
            dh, dm = d[1], d[2]
            rh, rm = r[1], r[2]
            lines.append(
                f"| {name} | {n} | "
                + " | ".join(f"{dh[k]:.2f}" for k in KS) + f" | {dm:.3f} | "
                + " | ".join(f"{rh[k]:.2f}" for k in KS) + f" | {rm:.3f} |"
            )
    return lines + [""]


def _pool_table(title, groups):
    lines = [f"### {title}", "", f"| group | n | gold in dense top {N_RERANK_CANDIDATES} |",
             "|---|---:|---:|"]
    for name, sub in groups:
        if not sub:
            continue
        hit = sum(1 for x in sub if x["pool_hit"]) / len(sub)
        lines.append(f"| {name} | {len(sub)} | {hit:.2f} |")
    return lines + [""]


def _rank_text(rank):
    return "none" if rank is None else str(rank)


def run_rerank_report():
    from src.retrieval.rerank import load_reranker, rerank

    load_reranker()
    rerank_rows = []
    unanswerable_scores = []

    to_score = [
        (i, r) for i, r in enumerate(rows)
        if r["category"] == "unanswerable" or any(g for g in r["gold_chunk_ids"].split(";") if g)
    ]
    for idx, (i, r) in enumerate(to_score, 1):
        gold = {g for g in r["gold_chunk_ids"].split(";") if g}
        full_order = np.argsort(-S[i])
        pool_order = full_order[:N_RERANK_CANDIDATES]
        candidates = [(chunks[j], float(S[i][j])) for j in pool_order]
        reranked = rerank(r["question"], candidates, top_n=None)

        if idx % 10 == 0 or idx == len(to_score):
            print(f"[rerank] {idx}/{len(to_score)} questions scored")

        dense_top1 = float(S[i][full_order[0]])
        rerank_top1 = float(reranked[0]["rerank_score"]) if reranked else None

        if r["category"] == "unanswerable":
            unanswerable_scores.append((r["q_id"], rerank_top1))
            continue

        dense_rank = None
        for pos, j in enumerate(full_order, 1):
            if ids[j] in gold:
                dense_rank = pos
                break

        rerank_rank = None
        for item in reranked:
            if item["chunk"]["chunk_id"] in gold:
                rerank_rank = item["rerank_rank"]
                break

        pool_hit = any(ids[j] in gold for j in pool_order)
        rerank_rows.append({
            "q_id": r["q_id"],
            "question": r["question"],
            "category": r["category"],
            "language": r["language"],
            "dense_rank": dense_rank,
            "rerank_rank": rerank_rank,
            "dense_top1": dense_top1,
            "rerank_top1": rerank_top1,
            "pool_hit": pool_hit,
        })

    R = ["# Reranker retrieval comparison (dense vs dense+rerank)", "",
         f"Chunks: {len(chunks)}. Scored answerable questions: {len(rerank_rows)}. "
         f"Unanswerable: {len(unanswerable_scores)}. "
         f"Dense pool for reranking: top {N_RERANK_CANDIDATES}.", "",
         "Dense rank is the full dense ranking. Rerank rank is the final rank after "
         "reranking the dense pool.", ""]

    R += _side_table("Overall", [("all", rerank_rows)])
    cats = sorted({x["category"] for x in rerank_rows})
    R += _side_table("By category",
                     [(c, [x for x in rerank_rows if x["category"] == c]) for c in cats])
    langs = sorted({x["language"] for x in rerank_rows})
    R += _side_table("By language",
                     [(g, [x for x in rerank_rows if x["language"] == g]) for g in langs])

    R += _pool_table(f"Pool ceiling (Hit@{N_RERANK_CANDIDATES} of dense pool)",
                     [("all", rerank_rows)]
                     + [(c, [x for x in rerank_rows if x["category"] == c]) for c in cats]
                     + [(g, [x for x in rerank_rows if x["language"] == g]) for g in langs])

    fixed = [x for x in rerank_rows
             if (x["dense_rank"] is None or x["dense_rank"] > 5)
             and x["rerank_rank"] is not None and x["rerank_rank"] <= 5]
    broken = [x for x in rerank_rows
              if x["dense_rank"] is not None and x["dense_rank"] <= 5
              and (x["rerank_rank"] is None or x["rerank_rank"] > 5)]
    unchanged = [x for x in rerank_rows
                 if (x["dense_rank"] is None or x["dense_rank"] > 5)
                 and (x["rerank_rank"] is None or x["rerank_rank"] > 5)]

    R += ["## Rank changes around top 5", "",
          f"- fixed (gold moved into top 5): {len(fixed)}/{len(rerank_rows)}",
          f"- broken (gold moved out of top 5): {len(broken)}/{len(rerank_rows)}",
          f"- unchanged misses (gold not in top 5 before or after): {len(unchanged)}/{len(rerank_rows)}",
          ""]

    for label, subset in (("Fixed", fixed), ("Broken", broken), ("Unchanged misses", unchanged)):
        R.append(f"### {label}: {len(subset)}")
        for x in subset:
            R.append(
                f"- **{x['q_id']}** ({x['category']}, {x['language']}) "
                f"dense {_rank_text(x['dense_rank'])} -> rerank {_rank_text(x['rerank_rank'])}: "
                f"{x['question'][:90]}"
            )
        R.append("")

    R += ["## Top-1 reranker score distribution", ""]
    ans_scores = [x["rerank_top1"] for x in rerank_rows if x["rerank_top1"] is not None]
    if ans_scores:
        R.append(
            f"- answerable questions: min {min(ans_scores):.2f}, "
            f"median {float(np.median(ans_scores)):.2f}, max {max(ans_scores):.2f}"
        )
    if unanswerable_scores:
        R.append("- unanswerable: " + ", ".join(
            f"{q} {s:.2f}" if s is not None else f"{q} n/a"
            for q, s in unanswerable_scores
        ))
    R.append("")

    RERANK_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    RERANK_REPORT_PATH.write_text("\n".join(R) + "\n", encoding="utf-8")
    print(f"rerank report -> {RERANK_REPORT_PATH}")


if args.rerank:
    run_rerank_report()