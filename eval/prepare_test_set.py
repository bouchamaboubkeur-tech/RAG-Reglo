"""
prepare_test_set.py
Normalizes your test CSV (format only, questions and answers are untouched) and
fills gold_chunk_ids from data/chunks.jsonl.

Input : data/test_set.csv (or data/test.csv, or test.csv)
Output: data/test_set_clean.csv   (the original is never modified)

Run:  python prepare_test_set.py
"""
import csv
import json
import re
import sys
from pathlib import Path

if __package__ is None:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import CHUNKS_PATH as CHUNKS, DATA_DIR, ROOT, TEST_SET_PATH as OUT

SRC = next((p for p in [DATA_DIR / "test_set.csv", DATA_DIR / "test.csv", ROOT / "test.csv"]
            if p.exists()), None)
COMPONENT_LABELS = {"polytechnique", "ecole_droit", "biosphera", "diosphera", "chimie"}
VALID = {"single", "multi", "conflict", "unanswerable"}
COLS = ["q_id", "question", "language", "category", "expected_answer",
        "gold_doc_ids", "gold_article", "gold_chunk_ids", "notes"]


def is_child(parent, child):
    return bool(re.match(rf"^{re.escape(parent)}(?:[.\-]\d+|[a-z])$", child))


def split_list(s):
    return [x.strip() for x in re.split(r"[;,]", s or "") if x.strip()]


def main():
    if SRC is None:
        raise SystemExit("test CSV not found (looked for data/test_set.csv, data/test.csv, test.csv)")
    chunks = [json.loads(l) for l in open(CHUNKS, encoding="utf-8")]
    rows = list(csv.DictReader(open(SRC, encoding="utf-8", newline="")))
    out, warnings = [], []

    for r in rows:
        qid = r["q_id"].strip()
        notes = (r.get("notes") or "").strip()
        cat = r["category"].strip().lower()
        if cat in COMPONENT_LABELS:
            notes = (notes + "; " if notes else "") + f"component={cat}"
            cat = "single"
        docs = [d.lower().replace("doc", "").zfill(2) for d in split_list(r["gold_doc_ids"])]
        arts = [a.lower() for a in split_list(r["gold_article"])]

        ids = []
        for d in docs:
            for a in arts:
                found = [c["chunk_id"] for c in chunks
                         if c["doc_id"] == d and c["article"]
                         and (c["article"] == a or is_child(a, c["article"]))]
                if not found:
                    warnings.append(f"{qid}: no chunk for doc {d} article {a}")
                ids += found
        ids = list(dict.fromkeys(ids))

        if not docs:
            cat = "unanswerable"
        elif cat not in VALID:
            warnings.append(f"{qid}: unknown category '{cat}'")

        out.append({
            "q_id": qid, "question": r["question"].strip(), "language": r["language"].strip(),
            "category": cat, "expected_answer": r["expected_answer"].strip(),
            "gold_doc_ids": ";".join(docs), "gold_article": ";".join(arts),
            "gold_chunk_ids": ";".join(ids), "notes": notes,
        })
        print(f"{qid:<4} {cat:<13} {len(ids):>2} chunks  {';'.join(ids[:4])}{' ...' if len(ids) > 4 else ''}")

    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        w.writerows(out)

    print(f"\n{len(out)} questions -> {OUT}")
    if warnings:
        print("\nWARNINGS (these questions have no gold chunk, check doc id / article number):")
        for w_ in warnings:
            print("  -", w_)
    else:
        print("No warnings: every gold article was found in chunks.jsonl.")


if __name__ == "__main__":
    main()
