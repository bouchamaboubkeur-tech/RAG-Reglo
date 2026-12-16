"""Embedding router: message → route (chat / meta / follow_up / research).

Loads app/router_index.npz, embeds the message once with the same bge-m3
used by retrieval, and scores each route by max-similarity to its exemplars.
Applies floor + margin; falls back to a safe default on low confidence.
"""

import sys
from pathlib import Path

import numpy as np
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import (
    ROUTER_INDEX_PATH,
    ROUTER_CONFIDENCE_FLOOR,
    ROUTER_MIN_MARGIN,
)

ROUTES = ("chat", "meta", "follow_up", "research")

FOLLOWUP_STARTERS = (
    "et ", "and ", "pour ", "for ", "et pour ", "and for ",
    "mais ", "but ", "sinon ", "otherwise ", "du coup ",
)
REFERENCE_WORDS = {
    "it", "this", "that", "they", "them", "there",
    "ça", "cela", "celui", "celle", "ceux", "celles",
    "celui-ci", "celui-là", "celle-ci", "celle-là",
    "ceux-ci", "ceux-là", "celles-ci", "celles-là",
    "pareil", "même", "aussi",
}
PUNCT = "?!.,;:'\"()[]"


def _clean_word(w):
    return w.strip(PUNCT)


def looks_like_followup_shape(message, has_history):
    """Cheap heuristic used only as the safe default when router is unsure."""
    if not has_history:
        return False
    q = message.lower().strip()
    if any(q.startswith(s) for s in FOLLOWUP_STARTERS):
        return True
    words = [_clean_word(w) for w in q.split()]
    words = [w for w in words if w]
    if len(words) <= 4:
        return True
    if any(w in REFERENCE_WORDS for w in words):
        return True
    return False


class Router:
    def __init__(self, index_path=None, embedder=None):
        index_path = index_path or ROUTER_INDEX_PATH
        data = np.load(index_path, allow_pickle=False)
        self.vectors = data["vectors"].astype(np.float32)
        self.texts = data["texts"]
        self.routes = data["routes"]
        self.model_name = str(data["model_name"].item())
        self.embedder = embedder or SentenceTransformer(self.model_name, device="cpu")
        self.floor = ROUTER_CONFIDENCE_FLOOR
        self.margin = ROUTER_MIN_MARGIN

    def embed(self, text):
        v = self.embedder.encode(
            [text], normalize_embeddings=True, convert_to_numpy=True
        )[0]
        return v.astype(np.float32)

    def classify(self, message, has_history=False):
        q_vec = self.embed(message)
        sims = self.vectors @ q_vec

        route_scores = {}
        for r in ROUTES:
            mask = self.routes == r
            route_scores[r] = float(sims[mask].max()) if mask.any() else -1.0

        ranked = sorted(route_scores.items(), key=lambda kv: -kv[1])
        raw_route, best_score = ranked[0]
        second_route, second_score = ranked[1]
        margin = best_score - second_score

        confident = (best_score >= self.floor) and (margin >= self.margin)
        fallback_used = not confident
        demoted = False

        if confident:
            route = raw_route
            if route == "follow_up" and not has_history:
                route = "research"
                demoted = True
        else:
            route = "follow_up" if looks_like_followup_shape(message, has_history) else "research"

        return {
            "route": route,
            "raw_route": raw_route,
            "score": best_score,
            "margin": margin,
            "fallback_used": fallback_used,
            "demoted": demoted,
            "top2": [(ranked[0][0], round(ranked[0][1], 3)),
                     (ranked[1][0], round(ranked[1][1], 3))],
        }


if __name__ == "__main__":
    import sys
    msg = sys.argv[1] if len(sys.argv) > 1 else "bonjour"
    r = Router()
    out = r.classify(msg, has_history=False)
    print(f"message: {msg!r}")
    print(f"route: {out['route']}  score: {out['score']:.3f}  margin: {out['margin']:.3f}")
    print(f"fallback_used: {out['fallback_used']}  demoted: {out['demoted']}")
    print(f"top2: {out['top2']}")