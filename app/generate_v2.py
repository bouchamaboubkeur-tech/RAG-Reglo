"""LLM-facing code for Option C: RAG with history + the meta route.

- answer_question_v2(retrieval_query, message, res, history) -> record
- reply_meta(message, history) -> dict
- SYSTEM_V2 = base SYSTEM + one history rule
- META_SYSTEM = instructions for conversation-management

Retrieval and citation check are reused from src.generate / src.retrieval.
E3: answer_question_v2 now uses the shared retrieve_context(), so the
chatbot uses exactly the same dense+rerank retrieval as the pipeline.
"""

import json
import sys
import time
import urllib.request
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = APP_DIR.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import (
    LLM_MODEL as MODEL,
    NUM_CTX,
    OLLAMA_URL as URL,
)
from src.generate import (
    SCHEMA,
    SYSTEM as BASE_SYSTEM,
    check_citation,
    parse_output,
    retrieve_context,
)

from app.config import META_MAX_TOKENS

SYSTEM_V2 = BASE_SYSTEM + """

Additional rule for conversations:
8. If the user's message refers to something discussed in the conversation history
   (a previous question or answer), resolve that reference using the history.
   The factual claim must still be backed by a passage you cite in this turn."""

META_SYSTEM = """You are the Réglo assistant, a chatbot for Université Paris-Saclay
regulations. You are now in CONVERSATION MANAGEMENT mode: the user is asking you to
repeat, shorten, translate, clarify, or reformulate your previous answer.

Rules:
1. Use ONLY the conversation history. Do not add new factual claims.
2. Reply in the language of the user's message.
3. Be concise. If the user asks to translate, reply only with the translation.
4. If the user is actually asking a new factual question, say so briefly
   ("I need to look that up") - do not invent an answer.
5. Never invent regulations, dates, or numbers."""


def _preview(text, n=150):
    text = (text or "").strip().replace("\n", " ")
    return text if len(text) <= n else text[:n] + "..."


def build_answer_prompt(message, hits, docs, history):
    parts = []
    if history:
        parts.append("Conversation so far:")
        for t in history[-3:]:
            parts.append(f"Q: {t.question}")
            parts.append(f"A: {_preview(t.answer)}")
        parts.append("")

    blocks = []
    for n, (c, _) in enumerate(hits, 1):
        title = docs.get(c["doc_id"], {}).get("title", c["doc_id"])
        blocks.append(
            f"[Passage {n}]\nchunk_id: {c['chunk_id']}\nDocument: {title}\n"
            f"Component: {c['component']}\nSection: {c['heading_path']}\n{c['text']}"
        )
    parts.extend(blocks)
    parts.append(f"\nQuestion: {message}")
    return "\n\n".join(parts)


def ask_answer_llm(prompt):
    body = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_V2},
            {"role": "user", "content": prompt},
        ],
        "think": False,
        "stream": False,
        "format": SCHEMA,
        "options": {"num_ctx": NUM_CTX, "temperature": 0},
    }
    req = urllib.request.Request(
        URL,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=600) as resp:
        return json.load(resp)


def answer_question_v2(retrieval_query, message, res, history):
    """RAG with history. retrieval_query is what retrieval uses (may be glued for
    follow-ups); message is what goes into the prompt's Question: line."""
    t0 = time.time()
    candidates, context = retrieve_context(retrieval_query, res)
    prompt = build_answer_prompt(message, context, res["docs"], history)
    data = ask_answer_llm(prompt)
    raw = data["message"]["content"]
    parsed, parse_error = parse_output(raw)
    checks = check_citation(parsed, context)
    return {
        "question": message,
        "retrieval_query": retrieval_query,
        "candidates": candidates,
        "context_chunks": [c["chunk_id"] for c, _ in context],
        "top1_rerank_score": candidates[0].get("rerank_score") if candidates else None,
        "raw_output": raw,
        "parse_error": parse_error,
        "parsed": parsed,
        "checks": checks,
        "latency_s": round(time.time() - t0, 2),
        "tokens": {
            "input": data.get("prompt_eval_count"),
            "output": data.get("eval_count"),
        },
    }


def build_meta_prompt(message, history):
    parts = ["Conversation history:"]
    for t in history[-3:]:
        parts.append(f"User: {t.question}")
        parts.append(f"Assistant: {t.answer}")
        parts.append("")
    parts.append(f"User: {message}")
    parts.append("Assistant:")
    return "\n".join(parts)


def ask_meta_llm(prompt):
    body = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": META_SYSTEM},
            {"role": "user", "content": prompt},
        ],
        "think": False,
        "stream": False,
        "options": {
            "num_ctx": NUM_CTX,
            "temperature": 0,
            "num_predict": META_MAX_TOKENS,
        },
    }
    req = urllib.request.Request(
        URL,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=300) as resp:
        data = json.load(resp)
    return (data.get("message", {}).get("content") or "").strip()


def reply_meta(message, history):
    t0 = time.time()
    prompt = build_meta_prompt(message, history)
    answer = ask_meta_llm(prompt)
    return {
        "question": message,
        "answer": answer,
        "latency_s": round(time.time() - t0, 2),
    }