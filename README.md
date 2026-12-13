# Réglo

A grounded RAG assistant for **Université Paris-Saclay** academic regulations.  
Réglo answers student questions strictly from official documents, provides verbatim French quotes with article references and source links, and refuses (`NOT_FOUND`) when the retrieved passages do not cover the question.

## Repository Structure

```text
├── documents.csv              # Source document metadata (doc_id, title, url, authority_level)
├── pyproject.toml             # Project metadata and dependencies
├── src/
│   ├── config.py              # Central paths and model configuration
│   ├── ingest/                # PDF extraction, markdown cleaning, and article chunking
│   ├── retrieval/             # Dense retrieval (bge-m3) with room for hybrid/reranking
│   ├── generate.py            # Prompting, structured JSON output, and quote verification
│   └── pipeline.py            # End-to-end question/test-set runner with logging
├── eval/
│   ├── test_set.csv           # Cleaned evaluation questions and gold chunk IDs
│   ├── prepare_test_set.py    # Normalizes test CSV and resolves gold_chunk_ids
│   ├── evaluate_retrieval.py  # Dense baseline (Hit@k, MRR) + embedding cache builder
│   ├── evaluate_answers.py    # End-to-end failure classification & metrics
│   └── diagnose_quotes.py     # Diagnostic breakdown for unverified quotes
├── scripts/
│   └── check_llm.py           # Local Ollama sanity check
├── data/
│   ├── raw/                   # Untouched source PDFs
│   ├── extracted/             # Raw markdown extracted per document
│   ├── clean/                 # Cleaned markdown + CLEANING_REPORT.md
│   ├── chunks.jsonl           # Final chunks with metadata
│   └── chunk_report.md        # Chunking statistics
├── tests/                     # Unit tests (planned)
└── app/                       # Minimal CLI / web interface (planned)
```

## Setup

```bash
pip install -e .
```

Make sure [Ollama](https://ollama.com/) is running locally with `qwen3:8b` pulled:

```bash
ollama pull qwen3:8b
py scripts/check_llm.py
```

## Usage

### 1. Corpus Ingestion (if rebuilding from raw PDFs)

```bash
py -m src.ingest.extract
py -m src.ingest.clean
py -m src.ingest.chunk
```

### 2. Build Embedding Cache & Evaluate Retrieval

```bash
py eval/evaluate_retrieval.py
```

### 3. Run the End-to-End Pipeline

Ask a single question:

```bash
py -m src.pipeline "Sous combien de jours dois-je justifier une absence ?"
```

Run against the full test set (logs to `eval/results/<run_id>/`):

```bash
py -m src.pipeline --test eval/test_set.csv --tag baseline
```

### 4. Evaluate Answers & Diagnose Quotes

```bash
py eval/evaluate_answers.py
py eval/diagnose_quotes.py
```
