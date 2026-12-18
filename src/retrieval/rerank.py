"""Cross-encoder reranking for Réglo.

The dense retriever gives a candidate pool. This module scores each
(question, chunk) pair with BAAI/bge-reranker-v2-m3 on CPU and returns
the list sorted by rerank score.

Scores are sigmoid-normalised to 0-1, and the raw logit is kept too.
A small JSONL cache avoids recomputing the same (question, chunk, model)
scores during repeated experiments.
"""

import hashlib
import json
import math
from pathlib import Path

from sentence_transformers import CrossEncoder

from src.config import (
    RERANKER_MODEL,
    RERANK_BATCH_SIZE,
    RERANK_CACHE_PATH,
    RERANK_MAX_LENGTH,
)

_RERANKER = None
_CACHE = None
_TRUNC_REPORTED = False


def score_text(chunk):
    """Text sent to the reranker.

    Change this single function later if you want heading_path + text
    instead of text_for_embedding.
    """
    return chunk["text_for_embedding"]


def load_reranker(device=None):
    """Load the cross-encoder once (GPU when available, else CPU)."""
    global _RERANKER
    if _RERANKER is None:
        if device is None:
            import torch
            device = "cuda" if torch.cuda.is_available() else "cpu"
        _RERANKER = CrossEncoder(
            RERANKER_MODEL,
            device=device,
            max_length=RERANK_MAX_LENGTH,
        )
    return _RERANKER


def _cache_key(question, chunk_id):
    raw = f"{RERANKER_MODEL}\n{question}\n{chunk_id}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _load_cache():
    cache = {}
    if not RERANK_CACHE_PATH.exists():
        return cache
    for line in RERANK_CACHE_PATH.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            item = json.loads(line)
            cache[item["key"]] = item
        except (json.JSONDecodeError, KeyError):
            continue
    return cache


def _append_cache(entries):
    if not entries:
        return
    RERANK_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(RERANK_CACHE_PATH, "a", encoding="utf-8") as f:
        for item in entries:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")


def _sigmoid(raw):
    """Stable sigmoid for the raw cross-encoder logit."""
    if raw >= 0:
        z = math.exp(-raw)
        return 1.0 / (1.0 + z)
    z = math.exp(raw)
    return z / (1.0 + z)


def _token_length(text):
    tokenizer = getattr(_RERANKER, "tokenizer", None)
    if tokenizer is None:
        return len(text.split())
    try:
        return len(tokenizer.encode(text, add_special_tokens=True, truncation=False))
    except TypeError:
        return len(tokenizer.encode(text, add_special_tokens=True))


def _report_truncation_once(texts):
    """Print once how many chunks exceed max_length and are truncated."""
    global _TRUNC_REPORTED
    if _TRUNC_REPORTED:
        return
    _TRUNC_REPORTED = True
    too_long = sum(1 for t in texts if _token_length(t) > RERANK_MAX_LENGTH)
    print(
        f"[rerank] {too_long}/{len(texts)} chunks exceed "
        f"max_length={RERANK_MAX_LENGTH} tokens and are truncated"
    )


def rerank(question, candidates, top_n=None):
    """Rerank dense candidates.

    candidates: list of (chunk, dense_score), in dense rank order.
    Returns a list of dicts sorted by rerank score:
        chunk, dense_score, dense_rank, rerank_score, rerank_raw_score, rerank_rank
    """
    global _CACHE

    candidates = list(candidates)
    if not candidates:
        return []

    load_reranker()
    if _CACHE is None:
        _CACHE = _load_cache()

    _report_truncation_once([score_text(c) for c, _ in candidates])

    missing = []
    score_by_key = {}

    for dense_rank, (chunk, dense_score) in enumerate(candidates, 1):
        key = _cache_key(question, chunk["chunk_id"])
        cached = _CACHE.get(key)
        if cached is not None and "raw" in cached and "score" in cached:
            score_by_key[key] = (float(cached["raw"]), float(cached["score"]))
        else:
            missing.append((dense_rank, chunk, dense_score, key))

    if missing:
        pairs = [(question, score_text(chunk)) for _, chunk, _, _ in missing]
        raw_scores = _RERANKER.predict(
            pairs,
            batch_size=RERANK_BATCH_SIZE,
            show_progress_bar=False,
        )
        new_entries = []
        for (_, chunk, _, key), raw in zip(missing, raw_scores):
            raw = float(raw)
            score = _sigmoid(raw)
            score_by_key[key] = (raw, score)
            _CACHE[key] = {
                "key": key,
                "model": RERANKER_MODEL,
                "question": question,
                "chunk_id": chunk["chunk_id"],
                "raw": raw,
                "score": score,
            }
            new_entries.append(_CACHE[key])
        _append_cache(new_entries)

    items = []
    for dense_rank, (chunk, dense_score) in enumerate(candidates, 1):
        key = _cache_key(question, chunk["chunk_id"])
        raw, score = score_by_key[key]
        items.append({
            "chunk": chunk,
            "dense_score": float(dense_score),
            "dense_rank": dense_rank,
            "rerank_score": float(score),
            "rerank_raw_score": float(raw),
        })

    items.sort(key=lambda x: (-x["rerank_score"], x["dense_rank"]))
    for i, item in enumerate(items, 1):
        item["rerank_rank"] = i

    if top_n is not None:
        items = items[:top_n]
    return items