"""
Why did a quote fail the verbatim check?  (read-only diagnostic, changes nothing)

    py diagnose_quotes.py                       # latest run
    py diagnose_quotes.py eval/results/<run>

For every answered question whose quote is NOT found in the cited chunk, it
decides which of these causes explains it (first match wins):

  markdown      quote matches once markup characters (_ \\ * #) are ignored
                -> my check is too strict, not a model error
  ellipsis_ok   the model joined two excerpts with "..." but each part is verbatim
                -> the model broke the "copy exactly" rule, but the content is real
  crosses_chunks quote is verbatim in the whole article (p1+p2+...), but not in the
                single chunk cited -> a chunking effect, not a model error
  other_chunk   quote is verbatim in ANOTHER chunk given to the model
                -> right text, wrong chunk id
  near_verbatim >= 95% of the quote matches the chunk (typo, small edit)
                -> the model copied badly: shows the words that differ
  paraphrase    less than that -> the model rewrote or invented the "quote"
                -> a real groundedness problem

Output: a count per cause, then one line per question, and quote_diagnosis.csv
in the run folder.
"""
import csv
import difflib
import json
import re
import sys
from collections import Counter
from pathlib import Path

if __package__ is None:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import (
    CHUNKS_PATH as CHUNKS,
    EVAL_RESULTS_DIR as RESULTS,
    TEST_SET_PATH as TEST_SET,
)
from src.generate import norm   # same normalisation as the live check


def norm2(s):
    """norm() plus markup characters, which the model sometimes copies from the Markdown."""
    return re.sub(r"\s+", " ", re.sub(r"[_\\*#]", "", norm(s))).strip()


def article_key(chunk_id):
    """04_a9_p2 -> 04_a9  (the article that was split into parts)"""
    return re.sub(r"_p\d+$", "", chunk_id)


def diagnose(quote, cited_id, chunks, context_ids):
    q = norm2(quote)
    cited = norm2(chunks[cited_id]["text"]) if cited_id in chunks else ""
    if cited and q in cited:
        return "markdown", ""
    parts = [p.strip() for p in re.split(r"\.\.\.|\u2026", norm2(quote)) if len(p.strip()) >= 15]
    if len(parts) > 1 and cited and all(p in cited for p in parts):
        return "ellipsis_ok", ""
    key = article_key(cited_id)
    whole = " ".join(norm2(c["text"]) for cid, c in chunks.items() if article_key(cid) == key)
    if q in whole:
        return "crosses_chunks", ""
    for cid in context_ids:
        if cid != cited_id and cid in chunks and q in norm2(chunks[cid]["text"]):
            return "other_chunk", cid
    if not cited:
        return "paraphrase", "cited chunk not found"
    sm = difflib.SequenceMatcher(None, q, cited, autojunk=False)
    blocks = [b for b in sm.get_matching_blocks() if b.size]
    covered = sum(b.size for b in blocks) / max(len(q), 1)
    # parts of the quote that are NOT in the chunk (first 3)
    missing, pos = [], 0
    for b in blocks + [difflib.Match(len(q), 0, 0)]:
        if b.a > pos and len(q[pos:b.a].strip()) >= 2:
            missing.append(q[pos:b.a].strip()[:40])
        pos = b.a + b.size
    detail = f"{covered:.0%} matches; differs: {missing[:3]}"
    return ("near_verbatim" if covered >= 0.95 else "paraphrase"), detail


def main():
    run = Path(sys.argv[1]) if len(sys.argv) > 1 else max(
        (d for d in RESULTS.iterdir() if (d / "log.jsonl").exists()), key=lambda d: d.name)
    chunks = {}
    for line in CHUNKS.read_text(encoding="utf-8").splitlines():
        if line.strip():
            c = json.loads(line)
            chunks[c["chunk_id"]] = c
    records = [json.loads(l) for l in (run / "log.jsonl").read_text(encoding="utf-8").splitlines()
               if l.strip()]
    # the log may hold "row12"-style ids: recover the real q_id from the test set by question text
    qids = {}
    if TEST_SET.exists():
        text = TEST_SET.read_text(encoding="utf-8-sig")
        try:
            dialect = csv.Sniffer().sniff(text.splitlines()[0], delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        qids = {t["question"].strip(): t.get("q_id", "") for t in
                csv.DictReader(text.splitlines(), dialect=dialect)}
    rows = []
    for r in records:
        p = r["parsed"]
        if p["found"] and r["checks"]["quote_ok"] is False:
            cause, detail = diagnose(p["quote"], p["chunk_id"], chunks, r["context_chunks"])
            rows.append({"q_id": qids.get(r["question"].strip()) or str(r.get("question_id", "?")), "cited": p["chunk_id"],
                         "cause": cause, "detail": detail, "quote_start": p["quote"][:90]})
    counts = Counter(x["cause"] for x in rows)
    print(f"Run {run.name}: {len(rows)} quotes failed the check\n")
    for cause, n in counts.most_common():
        print(f"  {cause:15s} {n}")
    print()
    for x in sorted(rows, key=lambda x: x["cause"]):
        print(f"{x['cause']:15s} {x['q_id']:>5}  {x['cited']:12s} {x['detail']}")
    with open(run / "quote_diagnosis.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["q_id"])
        w.writeheader()
        w.writerows(rows)
    print(f"\nWritten: {run / 'quote_diagnosis.csv'}")


if __name__ == "__main__":
    main()
