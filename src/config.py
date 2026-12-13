"""Central paths and shared configuration for Réglo."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Data & corpus
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
EXTRACTED_DIR = DATA_DIR / "extracted"
CLEAN_DIR = DATA_DIR / "clean"
CHUNKS_PATH = DATA_DIR / "chunks.jsonl"
CHUNK_REPORT_PATH = DATA_DIR / "chunk_report.md"
EMB_CACHE_PATH = DATA_DIR / "emb_dense.npz"
DOCS_CSV = ROOT / "documents.csv"

# Evaluation
EVAL_DIR = ROOT / "eval"
EVAL_RESULTS_DIR = EVAL_DIR / "results"
TEST_SET_PATH = EVAL_DIR / "test_set.csv"
BASELINE_REPORT_PATH = EVAL_DIR / "baseline_results.md"

# Models & generation defaults
EMBEDDER_MODEL = "BAAI/bge-m3"
LLM_MODEL = "qwen3:8b"
OLLAMA_URL = "http://localhost:11434/api/chat"
TOP_K = 5
N_CANDIDATES = 10
NUM_CTX = 8192
