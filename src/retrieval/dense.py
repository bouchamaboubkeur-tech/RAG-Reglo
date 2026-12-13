"""Dense vector retrieval using BAAI/bge-m3 and cached chunk embeddings."""

import hashlib
import json
import sys

import numpy as np
from sentence_transformers import SentenceTransformer

from src.config import CHUNKS_PATH, EMB_CACHE_PATH, EMBEDDER_MODEL, N_CANDIDATES


def load_chunks(chunks_path=CHUNKS_PATH):
    """Load chunks from JSONL and compute an MD5 cache key over text_for_embedding."""
    with open(chunks_path, encoding="utf-8") as f:
        chunks = [json.loads(line) for line in f if line.strip()]
    texts = [c["text_for_embedding"] for c in chunks]
    key = hashlib.md5("\n".join(texts).encode("utf-8")).hexdigest()
    return chunks, key


def load_dense_index(chunks_path=CHUNKS_PATH, cache_path=EMB_CACHE_PATH, embedder_name=EMBEDDER_MODEL):
    """Load chunks, cached embeddings, and CPU embedder."""
    chunks, key = load_chunks(chunks_path)
    if not cache_path.exists():
        sys.exit(f"Embedding cache not found ({cache_path}): run `py -m eval.evaluate_retrieval` first.")
    cache = np.load(cache_path)
    if str(cache["key"]) != key:
        sys.exit("Embedding cache is out of date: run `py -m eval.evaluate_retrieval` first.")
    return {
        "chunks": chunks,
        "emb": cache["emb"],
        "embedder": SentenceTransformer(embedder_name, device="cpu"),
        "chunks_key": key,
    }


def retrieve_dense(question, res, k=N_CANDIDATES):
    """Return top-k (chunk, cosine_score) pairs for a query."""
    q = res["embedder"].encode([question], normalize_embeddings=True)[0]
    scores = res["emb"] @ q
    return [(res["chunks"][i], float(scores[i])) for i in np.argsort(-scores)[:k]]
