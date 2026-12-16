"""Smoke test for app/router_index.npz using max-similarity over 6 sample queries.

Usage:
    py app/test_router_index.py
"""

import sys
from pathlib import Path

import numpy as np
from sentence_transformers import SentenceTransformer

APP_DIR = Path(__file__).resolve().parent
ROOT = APP_DIR.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

INDEX_PATH = APP_DIR / "router_index.npz"
EXPECTED_ROUTES = ("chat", "meta", "follow_up", "research")

SAMPLES = [
    ("bonjour", "chat"),
    ("merci beaucoup", "chat"),
    ("tu peux répéter ?", "meta"),
    ("et pour les master ?", "follow_up"),
    ("combien de crédits pour valider ?", "research"),
    ("salut, quelle est la date de soutenance ?", "research"),
]


def main() -> None:
    """Validate router_index.npz structure and run 6 max-similarity sanity checks."""
    data = np.load(INDEX_PATH)
    vectors = data["vectors"]
    texts = data["texts"]
    routes = data["routes"]
    model_name = str(data["model_name"])

    assert vectors.ndim == 2, f"Expected 2D vectors, got {vectors.ndim}D"
    assert vectors.shape[0] == texts.shape[0] == routes.shape[0], (
        f"Shape mismatch: vectors={vectors.shape[0]}, texts={texts.shape[0]}, routes={routes.shape[0]}"
    )

    for route in EXPECTED_ROUTES:
        count = int(np.sum(routes == route))
        assert count > 0, f"Missing route '{route}' in index"

    embedder = SentenceTransformer(model_name, device="cpu")
    queries = [q for q, _ in SAMPLES]
    q_vecs = embedder.encode(queries, normalize_embeddings=True, show_progress_bar=False)

    for (query, expected), q_vec in zip(SAMPLES, q_vecs):
        scores = vectors @ q_vec
        best_idx = int(np.argmax(scores))
        predicted = str(routes[best_idx])
        score = float(scores[best_idx])
        status = "PASS" if predicted == expected else "FAIL"
        print(f"[{status}] {query!r} -> {predicted} (score={score:.4f}, expected={expected})")


if __name__ == "__main__":
    main()
