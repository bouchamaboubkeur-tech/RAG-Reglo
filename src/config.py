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
RERANK_CACHE_PATH = DATA_DIR / "rerank_scores.jsonl"
DOCS_CSV = ROOT / "documents.csv"

# Evaluation
EVAL_DIR = ROOT / "eval"
EVAL_RESULTS_DIR = EVAL_DIR / "results"
TEST_SET_PATH = EVAL_DIR / "test_set.csv"
BASELINE_REPORT_PATH = EVAL_DIR / "baseline_results.md"
RERANK_REPORT_PATH = EVAL_DIR / "rerank_results.md"

# Models & generation defaults
EMBEDDER_MODEL = "BAAI/bge-m3"
LLM_MODEL = "qwen3:8b"
OLLAMA_URL = "http://localhost:11434/api/chat"
TOP_K = 5
N_CANDIDATES = 10
NUM_CTX = 8192

# Reranker (experiment E3). With USE_RERANKER=False, run 0 is unchanged.
RERANKER_MODEL = "BAAI/bge-reranker-v2-m3"
USE_RERANKER = True
N_RERANK_CANDIDATES = 30
RERANK_MAX_LENGTH = 512
RERANK_BATCH_SIZE = 16