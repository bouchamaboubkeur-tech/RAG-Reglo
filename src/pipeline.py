"""
Réglo, step 8: end-to-end pipeline with logging.

One question:
    py pipeline.py "Quel est le délai pour ... ?"

Whole test set (creates eval/results/<run_id>/config.json + log.jsonl):
    py pipeline.py --test data/test_set_clean.csv
    py pipeline.py --test data/test_set_clean.csv --limit 10 --tag first-run

The log has one JSON line per question: candidates, context, raw model output,
citation checks, latency, tokens (spec, section 11). Metrics are computed
later by evaluate_answers.py; the summary printed here is only a quick look.

E3: make_config() records whether reranking was used and the reranker settings.
"""
import argparse
import csv
import hashlib
import json
import re
import time
from datetime import datetime
from pathlib import Path

from src import generate as g
from src.config import (
    EVAL_RESULTS_DIR as RESULTS,
    N_CANDIDATES,
    N_RERANK_CANDIDATES,
    RERANKER_MODEL,
    RERANK_MAX_LENGTH,
    USE_RERANKER,
)


# ---------- test set ----------

def pick(row, *names, default=""):
    for n in names:
        if n in row and row[n] is not None:
            return row[n].strip()
    return default


def load_test_set(path):
    text = Path(path).read_text(encoding="utf-8-sig")
    try:
        dialect = csv.Sniffer().sniff(text.splitlines()[0], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    rows = list(csv.DictReader(text.splitlines(), dialect=dialect))
    print(f"Test set columns: {list(rows[0].keys())}")
    items = []
    for i, r in enumerate(rows, 1):
        gold = re.findall(r"\w+", pick(r, "gold_chunk_ids", "gold_chunks", "gold", "gold_ids"))
        ans = pick(r, "answerable").lower()
        items.append({
            "question_id": pick(r, "q_id", "id", "question_id", "qid", default=f"row{i}"),
            "question": pick(r, "question", "question_text"),
            "language": pick(r, "language", "lang"),
            "category": pick(r, "category", "type"),
            "gold_chunk_ids": gold,
            "answerable": (ans in ("1", "true", "yes", "oui")) if ans else bool(gold),
        })
    return items


# ---------- run ----------

def file_md5(path):
    return hashlib.md5(Path(path).read_bytes()).hexdigest()[:10]


def make_config(res):
    rerank_py = Path(g.__file__).resolve().parent / "retrieval" / "rerank.py"
    return {
        "generator": g.MODEL,
        "embedder": g.EMBEDDER,
        "retrieval": "dense + rerank" if USE_RERANKER else "dense only",
        "use_reranker": USE_RERANKER,
        "reranker": RERANKER_MODEL if USE_RERANKER else None,
        "n_rerank_candidates": N_RERANK_CANDIDATES if USE_RERANKER else None,
        "rerank_max_length": RERANK_MAX_LENGTH if USE_RERANKER else None,
        "top_k_to_llm": g.TOP_K,
        "n_candidates_logged": N_RERANK_CANDIDATES if USE_RERANKER else N_CANDIDATES,
        "num_ctx": g.NUM_CTX,
        "temperature": 0,
        "chunks_md5": res["chunks_key"][:10],
        "n_chunks": len(res["chunks"]),
        "generate_py_md5": file_md5(g.__file__),
        "pipeline_py_md5": file_md5(__file__),
        "rerank_py_md5": file_md5(rerank_py) if rerank_py.exists() else None,
    }


def run_test_set(path, limit, tag):
    items = load_test_set(path)
    if limit:
        items = items[:limit]
    res = g.load_resources()
    run_id = datetime.now().strftime("%Y%m%d-%H%M%S") + (f"-{tag}" if tag else "")
    out = RESULTS / run_id
    out.mkdir(parents=True, exist_ok=True)
    config = make_config(res)
    config["test_set"] = str(path)
    config["n_questions"] = len(items)
    (out / "config.json").write_text(json.dumps(config, indent=2), encoding="utf-8")
    print(f"Run {run_id}: {len(items)} questions -> {out}")

    records = []
    with open(out / "log.jsonl", "w", encoding="utf-8") as log:
        for n, item in enumerate(items, 1):
            record = g.answer_question(item["question"], res)
            record.update({"run_id": run_id, **{k: item[k] for k in (
                "question_id", "language", "category", "gold_chunk_ids", "answerable")}})
            log.write(json.dumps(record, ensure_ascii=False) + "\n")
            log.flush()  # a crash keeps everything done so far
            records.append(record)
            p = record["parsed"]
            print(f"[{n}/{len(items)}] {item['question_id']}  found={p['found']}  "
                  f"quote_ok={record['checks']['quote_ok']}  {record['latency_s']}s")
    summary(records)


def summary(records):
    """Quick look only. Real metrics, by category and language, come in evaluate_answers.py."""
    ans = [r for r in records if r["answerable"]]
    unans = [r for r in records if not r["answerable"]]
    answered = [r for r in ans if r["parsed"]["found"]]
    cited_gold = [r for r in answered if r["parsed"]["chunk_id"] in r["gold_chunk_ids"]]
    quote_ok = [r for r in answered if r["checks"]["quote_ok"]]
    refused_ok = [r for r in unans if not r["parsed"]["found"]]
    lat = sorted(r["latency_s"] for r in records)
    print("\n=== Quick summary ===")
    print(f"Questions: {len(records)} (answerable {len(ans)}, unanswerable {len(unans)})")
    print(f"Unanswerable correctly refused: {len(refused_ok)}/{len(unans)}")
    print(f"Answerable wrongly refused:     {len(ans) - len(answered)}/{len(ans)}")
    print(f"Answered, cited chunk in gold:  {len(cited_gold)}/{len(answered)}")
    print(f"Answered, quote verified:       {len(quote_ok)}/{len(answered)}")
    print(f"Unparsable model outputs:       {sum(r['parse_error'] for r in records)}")
    if lat:
        print(f"Latency: median {lat[len(lat) // 2]} s, max {lat[-1]} s")


def run_single(question):
    res = g.load_resources()
    record = g.answer_question(question, res)
    RESULTS.mkdir(parents=True, exist_ok=True)
    with open(RESULTS / "adhoc.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"time": time.strftime("%Y-%m-%d %H:%M:%S"), **record},
                           ensure_ascii=False) + "\n")
    print("\nRetrieved:")
    for c in record["candidates"][:g.TOP_K]:
        dense_rank = c.get("dense_rank")
        dense_score = c.get("dense_score")
        rerank_score = c.get("rerank_score")
        parts = [f"  {c['rank']}. {c['chunk_id']}"]
        if dense_rank is not None:
            parts.append(f"dense#{dense_rank}")
        if dense_score is not None:
            parts.append(f"dense={dense_score:.2f}")
        if rerank_score is not None:
            parts.append(f"rerank={rerank_score:.2f}")
        print("  ".join(parts))
    print(f"\n{g.format_answer(record, res)}")
    print(f"\n[checks {record['checks']}, {record['latency_s']} s, tokens {record['tokens']}]")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("question", nargs="?", help="a single question")
    ap.add_argument("--test", help="path to the test set CSV")
    ap.add_argument("--limit", type=int, help="only the first N questions")
    ap.add_argument("--tag", default="", help="label added to the run folder name")
    a = ap.parse_args()
    if a.test:
        run_test_set(a.test, a.limit, a.tag)
    elif a.question:
        run_single(a.question)
    else:
        ap.error('give a question, or --test path/to/test_set.csv')


if __name__ == "__main__":
    main()