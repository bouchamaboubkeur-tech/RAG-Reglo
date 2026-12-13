"""
Réglo, step 7: generation with structured output and citation check.

This file is a library (pipeline.py imports it) and also a quick CLI:
    py generate.py "your question"

What changed compared with the previous version:
  - the model returns JSON (found / lang / answer / chunk_id / quote), not free text
  - the code builds title, article, date and link from the metadata (the model cannot invent them)
  - the code checks that the quote really is in the cited chunk
  - retrieval gets 10 candidates (for the logs), only the top 5 go to the model (same as before)
Retrieval itself is unchanged: dense bge-m3, same cache as baseline.py.
"""
import csv
import hashlib
import json
import re
import sys
import time
import unicodedata
import urllib.request
from pathlib import Path

from src.config import (
    CHUNKS_PATH as CHUNKS,
    DOCS_CSV as DOCS,
    EMB_CACHE_PATH as CACHE,
    EMBEDDER_MODEL as EMBEDDER,
    LLM_MODEL as MODEL,
    N_CANDIDATES,
    NUM_CTX,
    OLLAMA_URL as URL,
    TOP_K,
)
from src.retrieval.dense import load_dense_index, retrieve_dense as retrieve
MIN_QUOTE_CHARS = 15  # a quote shorter than this is not accepted as proof

SYSTEM = """You answer questions about Université Paris-Saclay regulations.
You reply with ONE JSON object and nothing else, with these fields:
  found    (true/false): true only if the passages answer the question
  lang     ("fr" or "en"): the language of the question
  answer   (string): the answer, written in the language of the question
  chunk_id (string): the id of the ONE passage that best supports the answer
  quote    (string): words copied EXACTLY from that passage (French, as written)

Rules:
1. Use ONLY the passages provided. Never use general knowledge.
2. Keep the answer short, key rule first. Keep every condition and exception that applies.
3. The quote must be copied character for character from the passage: no change,
   no ellipsis, no translation. Choose the one or two sentences that carry the rule.
4. A passage from one school or faculty applies only to that component. If it is
   unclear which component the student belongs to, say which one your answer is for.
5. If passages disagree, show both in the answer.
6. Do not decide an individual case. Explain the rule only.
7. If the passages do not answer the question: found=false, chunk_id="", quote="",
   and in answer say in one sentence that the documents do not give this information."""

SCHEMA = {
    "type": "object",
    "properties": {
        "found": {"type": "boolean"},
        "lang": {"type": "string", "enum": ["fr", "en"]},
        "answer": {"type": "string"},
        "chunk_id": {"type": "string"},
        "quote": {"type": "string"},
    },
    "required": ["found", "lang", "answer", "chunk_id", "quote"],
}

TEXTS = {
    "fr": {
        "answer": "Réponse", "source": "Source", "quote": "Extrait", "link": "Lien",
        "note": "Remarque",
        "contact": "Cette information n'a pas été trouvée dans les documents. "
                   "Contactez la scolarité de votre composante.",
        "unverified": "La citation n'a pas pu être vérifiée dans le document : "
                      "vérifiez la source avant de vous y fier.",
        "disclaimer": "Information générale, ne remplace pas une décision de votre composante.",
    },
    "en": {
        "answer": "Answer", "source": "Source", "quote": "Quote", "link": "Link",
        "note": "Note",
        "contact": "This information was not found in the documents. "
                   "Please contact the student office (scolarité) of your component.",
        "unverified": "The quote could not be verified in the document: "
                      "check the source before relying on it.",
        "disclaimer": "General information, it does not replace a decision by your component.",
    },
}


# ---------- loading ----------

def load_docs():
    """doc_id (two digits) -> row of documents.csv"""
    with open(DOCS, encoding="utf-8-sig", newline="") as f:
        rows = csv.DictReader(f, skipinitialspace=True)
        return {r["doc_id"].strip().zfill(2): {k: (v or "").strip() for k, v in r.items()}
                for r in rows}


def load_resources():
    """Load everything once: chunks, embeddings, documents, embedder (CPU)."""
    res = load_dense_index(CHUNKS, CACHE, EMBEDDER)
    res["docs"] = load_docs()
    return res


# ---------- prompt and model ----------

def build_prompt(question, hits, docs):
    blocks = []
    for n, (c, _) in enumerate(hits, 1):
        title = docs.get(c["doc_id"], {}).get("title", c["doc_id"])
        blocks.append(f"[Passage {n}]\nchunk_id: {c['chunk_id']}\nDocument: {title}\n"
                      f"Component: {c['component']}\nSection: {c['heading_path']}\n"
                      f"{c['text']}")
    return "\n\n".join(blocks) + f"\n\nQuestion: {question}"


def ask_llm(prompt):
    body = {
        "model": MODEL,
        "messages": [{"role": "system", "content": SYSTEM},
                     {"role": "user", "content": prompt}],
        "think": False,
        "stream": False,
        "format": SCHEMA,
        "options": {"num_ctx": NUM_CTX, "temperature": 0},
    }
    request = urllib.request.Request(URL, data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=600) as response:
        return json.load(response)


def parse_output(raw):
    """Return (parsed dict, parse_error bool). A broken output counts as 'not found'."""
    try:
        d = json.loads(raw)
        return {
            "found": bool(d.get("found")),
            "lang": d.get("lang") if d.get("lang") in ("fr", "en") else "fr",
            "answer": str(d.get("answer", "")).strip(),
            "chunk_id": str(d.get("chunk_id", "")).strip(),
            "quote": str(d.get("quote", "")).strip(),
        }, False
    except (json.JSONDecodeError, AttributeError, TypeError):
        return {"found": False, "lang": "fr", "answer": "", "chunk_id": "", "quote": ""}, True


# ---------- citation check ----------

def norm(s):
    """Light normalisation so harmless differences (spaces, apostrophes, markdown) don't fail the check."""
    s = unicodedata.normalize("NFKC", s)
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("\u00ab", '"').replace("\u00bb", '"')
    s = re.sub(r"[*#]", "", s)
    return re.sub(r"\s+", " ", s).casefold().strip()


def check_citation(parsed, context):
    """Did the model cite a passage it was given, and is the quote really inside it?"""
    if not parsed["found"]:
        return {"cited_in_context": None, "quote_ok": None}
    chunk = next((c for c, _ in context if c["chunk_id"] == parsed["chunk_id"]), None)
    quote = norm(parsed["quote"])
    ok = chunk is not None and len(quote) >= MIN_QUOTE_CHARS and quote in norm(chunk["text"])
    return {"cited_in_context": chunk is not None, "quote_ok": ok}


# ---------- one question, end to end ----------

def answer_question(question, res):
    """Returns a record with everything needed for the log and for display."""
    t0 = time.time()
    candidates = retrieve(question, res, N_CANDIDATES)
    context = candidates[:TOP_K]
    data = ask_llm(build_prompt(question, context, res["docs"]))
    raw = data["message"]["content"]
    parsed, parse_error = parse_output(raw)
    checks = check_citation(parsed, context)
    return {
        "question": question,
        "candidates": [{"chunk_id": c["chunk_id"], "rank": r, "score": round(s, 4)}
                       for r, (c, s) in enumerate(candidates, 1)],
        "context_chunks": [c["chunk_id"] for c, _ in context],
        "raw_output": raw,
        "parse_error": parse_error,
        "parsed": parsed,
        "checks": checks,
        "latency_s": round(time.time() - t0, 2),
        "tokens": {"input": data.get("prompt_eval_count"), "output": data.get("eval_count")},
    }


# ---------- display (format from the spec, section 10) ----------

def format_answer(record, res):
    p, checks = record["parsed"], record["checks"]
    t = TEXTS[p["lang"]]
    if not p["found"]:
        lines = [f"{t['answer']}: {p['answer'] or t['contact']}"]
        if p["answer"]:
            lines.append(f"{t['note']}: {t['contact']}")
    else:
        chunk = next((c for c in res["chunks"] if c["chunk_id"] == p["chunk_id"]), None)
        doc = res["docs"].get(chunk["doc_id"], {}) if chunk else {}
        date = doc.get("version_date") or "n/a"
        lines = [f"{t['answer']}: {p['answer']}"]
        if chunk:
            lines.append(f"{t['source']}: {doc.get('title', chunk['doc_id'])}, "
                         f"{chunk['heading_path']}, {date}")
        if checks["quote_ok"]:
            lines.append(f"{t['quote']}: \u00ab {p['quote']} \u00bb")
        if doc.get("url"):
            lines.append(f"{t['link']}: {doc['url']}")
        if not checks["quote_ok"]:
            lines.append(f"{t['note']}: {t['unverified']}")
    lines.append(f"({t['disclaimer']})")
    return "\n".join(lines)


def main():
    if len(sys.argv) != 2:
        sys.exit('Usage: py generate.py "your question"')
    res = load_resources()
    record = answer_question(sys.argv[1], res)
    print("\nRetrieved:")
    for c in record["candidates"][:TOP_K]:
        print(f"  {c['rank']}. {c['chunk_id']}  ({c['score']:.2f})")
    print(f"Tokens: {record['tokens']}   Latency: {record['latency_s']} s")
    print(f"Checks: {record['checks']}")
    print("\n" + format_answer(record, res))


if __name__ == "__main__":
    main()
