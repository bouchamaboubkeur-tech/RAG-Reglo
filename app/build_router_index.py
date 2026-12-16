"""Build the embedding router index and manifest from app/data/router_exemplars.json.

Usage:
    py app/build_router_index.py
"""

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from sentence_transformers import SentenceTransformer

APP_DIR = Path(__file__).resolve().parent
ROOT = APP_DIR.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import EMBEDDER_MODEL

ROUTES = ("chat", "meta", "follow_up", "research")
EXEMPLARS_PATH = APP_DIR / "data" / "router_exemplars.json"
INDEX_PATH = APP_DIR / "router_index.npz"
MANIFEST_PATH = APP_DIR / "router_index_manifest.json"


def load_exemplars(path: Path) -> tuple[list[str], list[str], dict[str, int], str]:
    """Load and validate exemplars JSON, returning texts, routes, counts, and SHA-256."""
    raw_bytes = path.read_bytes()
    json_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    data = json.loads(raw_bytes.decode("utf-8"))

    if set(data.keys()) != set(ROUTES):
        raise ValueError(f"Expected routes {ROUTES}, got {tuple(data.keys())}")

    texts: list[str] = []
    routes: list[str] = []
    per_route_count: dict[str, int] = {}
    seen: dict[str, str] = {}

    for route in ROUTES:
        items = data[route]
        if not isinstance(items, list) or not items:
            raise ValueError(f"Route '{route}' must be a non-empty list")
        per_route_count[route] = len(items)
        for text in items:
            if not isinstance(text, str) or not text.strip():
                raise ValueError(f"Invalid empty exemplar in route '{route}'")
            if text in seen:
                raise ValueError(f"Duplicate exemplar '{text}' in '{seen[text]}' and '{route}'")
            seen[text] = route
            texts.append(text)
            routes.append(route)

    return texts, routes, per_route_count, json_sha256


def main() -> None:
    """Encode exemplars and write router_index.npz and router_index_manifest.json."""
    texts, routes, per_route_count, json_sha256 = load_exemplars(EXEMPLARS_PATH)

    embedder = SentenceTransformer(EMBEDDER_MODEL, device="cpu")
    vectors = embedder.encode(texts, normalize_embeddings=True, show_progress_bar=False)
    vectors = np.asarray(vectors, dtype=np.float32)

    embedding_dim = int(vectors.shape[1])
    np.savez(
        INDEX_PATH,
        vectors=vectors,
        texts=np.asarray(texts, dtype=str),
        routes=np.asarray(routes, dtype=str),
        model_name=np.asarray(EMBEDDER_MODEL),
        embedding_dim=np.asarray(embedding_dim, dtype=np.int64),
    )

    manifest = {
        "model_name": EMBEDDER_MODEL,
        "embedding_dim": embedding_dim,
        "total_count": len(texts),
        "per_route_count": per_route_count,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "json_sha256": json_sha256,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"Model: {EMBEDDER_MODEL}")
    print(f"Matrix shape: {vectors.shape} (dtype={vectors.dtype})")
    print("Per-route counts:")
    for route in ROUTES:
        print(f"  {route:<10}: {per_route_count[route]}")
    print(f"Total: {len(texts)}")
    print(f"Wrote {INDEX_PATH.relative_to(ROOT)} and {MANIFEST_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
