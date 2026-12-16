"""Router-side configuration (all new, nothing from src/config.py changed)."""

from pathlib import Path

APP_DIR = Path(__file__).resolve().parent

ROUTER_INDEX_PATH = APP_DIR / "router_index.npz"
ROUTER_EXEMPLARS_PATH = APP_DIR / "router_exemplars.json"

# Tuning knobs — adjusted after running app/test_router.py
ROUTER_CONFIDENCE_FLOOR = 0.55
ROUTER_MIN_MARGIN = 0.05

# History sizing (used in later steps)
HISTORY_WINDOW_TURNS = 3
HISTORY_PREVIEW_CHARS = 150
META_MAX_TOKENS = 300