"""
Réglo, step 9: answer evaluation for one pipeline run.

    py evaluate_answers.py                                  # latest run in eval/results/
    py evaluate_answers.py eval/results/20261213-101500-run0
    py evaluate_answers.py eval/results/<run> --test data/test_set_clean.csv

Reads  <run>/log.jsonl  (made by pipeline.py) and the test set.
Writes <run>/metrics.md      tables by category and language, failure classes, cost
       <run>/failures.csv    only the questions that are not "ok", to read one by one
       <run>/review.csv      every question, with empty columns for the MANUAL checks
                             (correct? faithful?), because those two cannot be automatic

The log lines are matched to the test set by question text, so the real q_id,
expected_answer and gold chunks come from the test set, whatever the log says.

Failure classes (one per question, first match wins):
  bad_gold_id      the test set names gold chunk ids that do not exist in chunks.jsonl
                   (typo or wrong id format): the question is left out of the metrics,
                   fix the test set
  parse_error      the model output was not valid JSON
  missed_refusal   unanswerable question, but the model answered
  never_retrieved  no gold chunk in the candidate pool (10 for dense only, 30 with reranker)
  ranked_low       a gold chunk is in the pool but not in the 5 context chunks
  wrong_refusal    gold was in the context, the model said "not found"
  wrong_citation   gold was in the context, the model cited another chunk (may be a
                   valid alternative: read these by hand)
  quote_unverified right chunk cited, but the quote is not found in it (misquote, or
                   the check is too strict: read these by hand)
  ok               automatic checks passed (correctness and faithfulness still need a human)
"""
import argparse
import csv
import json
import re
import statistics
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
CLASSES = ["bad_gold_id", "parse_error", "missed_refusal", "never_retrieved", "ranked_low",
           "wrong_refusal", "wrong_citation", "quote_unverified", "ok"]


# ---------- loading ----------

def latest_run():
    runs = [d for d in RESULTS.iterdir() if d.is_dir() and (d / "log.jsonl").exists()]
    if not runs:
        raise SystemExit("No run with a log.jsonl in eval/results/")
    return max(runs, key=lambda d: d.name)  # folder names start with a timestamp


def read_csv(path):
    text = Path(path).read_text(encoding="utf-8-sig")
    try:
        dialect = csv.Sniffer().sniff(text.splitlines()[0], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    return list(csv.DictReader(text.splitlines(), dialect=dialect))


def load_records(run, test_path):
    records = [json.loads(line) for line in
               (run / "log.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    tests = {r["question"].strip(): r for r in read_csv(test_path)}
    known = None
    if CHUNKS.exists():
        known = {json.loads(l)["chunk_id"] for l in
                 CHUNKS.read_text(encoding="utf-8").splitlines() if l.strip()}
    unmatched, unknown_gold = 0, set()
    for r in records:
        t = tests.get(r["question"].strip())
        if t is None:
            unmatched += 1
            gold = list(r.get("gold_chunk_ids", []))
        else:
            gold = re.findall(r"\w+", t.get("gold_chunk_ids", ""))
            r["q_id"] = t.get("q_id", "")
            r["expected"] = t.get("expected_answer", "")
            r["category"] = t.get("category", r.get("category", ""))
            r["language"] = t.get("language", r.get("language", ""))
        raw_gold = list(gold)
        if known is not None:
            unknown_gold |= {x for x in gold if x not in known}
            gold = [x for x in gold if x in known]
        r.setdefault("q_id", r.get("question_id", ""))
        r.setdefault("expected", "")
        r["gold"] = set(gold)
        r["bad_gold"] = bool(raw_gold) and not gold   # all gold ids unknown
        r["answerable"] = None if r["bad_gold"] else bool(gold)
        r["status"] = classify(r)
    if unmatched:
        print(f"WARNING: {unmatched} log lines not found in the test set (matched by question text)")
    if unknown_gold:
        print(f"WARNING: gold ids not in chunks.jsonl, ignored: {sorted(unknown_gold)}")
    return records


# ---------- per-question classification ----------

def classify(r):
    p, ch, gold = r["parsed"], r["checks"], r["gold"]
    if r["bad_gold"]:
        return "bad_gold_id"
    if r["parse_error"]:
        return "parse_error"
    if not gold:
        return "missed_refusal" if p["found"] else "ok"
    if not gold & set(r["context_chunks"]):
        return "ranked_low" if gold & {c["chunk_id"] for c in r["candidates"]} else "never_retrieved"
    if not p["found"]:
        return "wrong_refusal"
    if p["chunk_id"] not in gold:
        return "wrong_citation"
    if not ch["quote_ok"]:
        return "quote_unverified"
    return "ok"


# ---------- metrics ----------

def frac(a, b):
    return f"{a}/{b} ({100 * a / b:.0f}%)" if b else "n/a"


def groups(records):
    out = [("all", records)]
    for key in ("category", "language"):
        for v in sorted({r.get(key, "") for r in records}):
            out.append((f"{key}={v or '?'}", [r for r in records if r.get(key, "") == v]))
    return out


def answerable_row(name, rs):
    a = [r for r in rs if r["answerable"] is True]
    if not a:
        return None
    in_ctx = [r for r in a if r["gold"] & set(r["context_chunks"])]
    all_ctx = [r for r in a if r["gold"] <= set(r["context_chunks"])]
    answered = [r for r in a if r["parsed"]["found"]]
    cited = [r for r in answered if r["parsed"]["chunk_id"] in r["gold"]]
    quote = [r for r in cited if r["checks"]["quote_ok"]]
    ok = [r for r in a if r["status"] == "ok"]
    return (f"| {name} | {len(a)} | {frac(len(in_ctx), len(a))} | {frac(len(all_ctx), len(a))} | "
            f"{frac(len(answered), len(a))} | {frac(len(cited), len(a))} | "
            f"{frac(len(quote), len(a))} | {frac(len(ok), len(a))} |")


def refusal_row(name, rs):
    u = [r for r in rs if r["answerable"] is False]
    if not u:
        return None
    refused = [r for r in u if not r["parsed"]["found"]]
    return f"| {name} | {len(u)} | {frac(len(refused), len(u))} |"


def report(records, run, config):
    L = [f"# Answer evaluation: {run.name}", ""]
    if config:
        L += ["Config: " + ", ".join(f"{k}={v}" for k, v in config.items()
                                     if k not in ("test_set",)), ""]
    n_a = sum(r["answerable"] is True for r in records)
    n_u = sum(r["answerable"] is False for r in records)
    n_b = len(records) - n_a - n_u
    L += [f"Questions: {len(records)} (answerable {n_a}, unanswerable {n_u}, "
          f"bad gold ids {n_b}: left out of the tables, fix the test set).",
          "Automatic checks only. 'ok' still needs a human check of correctness and faithfulness "
          "(see review.csv).", ""]

    L += ["## Answerable questions", "",
          "Context = the 5 passages given to the model. 'Cited in gold' = the cited chunk is one "
          "of the gold chunks. 'Fully ok' = cited in gold and quote verified.", "",
          "| group | n | gold in context | ALL gold in context | answered | cited in gold | "
          "quote verified | fully ok |", "|---|---:|---:|---:|---:|---:|---:|---:|"]
    L += [row for row in (answerable_row(n, rs) for n, rs in groups(records)) if row]

    L += ["", "## Unanswerable questions (correct behavior = refuse)", "",
          "| group | n | correctly refused |", "|---|---:|---:|"]
    L += [row for row in (refusal_row(n, rs) for n, rs in groups(records)) if row]

    L += ["", "## Failure classes", "", "| class | count | questions |", "|---|---:|---|"]
    counts = Counter(r["status"] for r in records)
    for c in CLASSES:
        ids = [str(r["q_id"]) for r in records if r["status"] == c]
        shown = ", ".join(ids[:15]) + (" ..." if len(ids) > 15 else "") if c != "ok" else ""
        L.append(f"| {c} | {counts.get(c, 0)} | {shown} |")

    lat = sorted(r["latency_s"] for r in records)
    tin = [r["tokens"]["input"] for r in records if r["tokens"].get("input")]
    tout = [r["tokens"]["output"] for r in records if r["tokens"].get("output")]
    L += ["", "## Operations (local model, cost = 0 euro)", "",
          f"- latency: median {statistics.median(lat):.1f} s, p90 {lat[int(0.9 * (len(lat) - 1))]:.1f} s, "
          f"max {lat[-1]:.1f} s, total {sum(lat) / 60:.1f} min",
          f"- tokens per question: input mean {statistics.mean(tin):.0f}, "
          f"output mean {statistics.mean(tout):.0f}" if tin and tout else "- tokens: not logged",
          ""]

    # Optional: only when the log contains top1_rerank_score (new E3 logs).
    scored = [(r.get("top1_rerank_score"), r["answerable"]) for r in records
              if r.get("top1_rerank_score") is not None]
    if scored:
        L += ["## Top-1 reranker score (when logged)", ""]
        for label, value in (("answerable", True), ("unanswerable", False)):
            xs = [s for s, a in scored if a is value]
            if xs:
                L.append(
                    f"- {label}: n={len(xs)}, min {min(xs):.2f}, "
                    f"median {statistics.median(xs):.2f}, max {max(xs):.2f}"
                )
        L.append("")

    return "\n".join(L)


# ---------- csv outputs ----------

def write_csv(path, records, review):
    cols = ["q_id", "category", "language", "status", "question", "expected_answer",
            "model_answer", "cited_chunk", "quote", "quote_ok", "gold_chunk_ids"]
    if review:
        cols += ["correct (y/n)", "faithful (y/n)", "notes"]
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for r in records:
            p = r["parsed"]
            row = [r["q_id"], r.get("category", ""), r.get("language", ""), r["status"],
                   r["question"], r["expected"], p["answer"], p["chunk_id"], p["quote"],
                   r["checks"]["quote_ok"], " ".join(sorted(r["gold"]))]
            w.writerow(row + ([""] * 3 if review else []))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run", nargs="?", help="run folder (default: latest)")
    ap.add_argument("--test", default=str(TEST_SET), help="test set CSV")
    a = ap.parse_args()
    run = Path(a.run) if a.run else latest_run()
    records = load_records(run, a.test)
    config = {}
    if (run / "config.json").exists():
        config = json.loads((run / "config.json").read_text(encoding="utf-8"))
    text = report(records, run, config)
    (run / "metrics.md").write_text(text, encoding="utf-8")
    write_csv(run / "failures.csv", [r for r in records if r["status"] != "ok"], review=False)
    write_csv(run / "review.csv", records, review=True)
    print(text)
    print(f"\nWritten in {run}: metrics.md, failures.csv, review.csv")


if __name__ == "__main__":
    main()