"""Extract text from raw regulation PDFs into data/extracted/<id>.md."""

from pathlib import Path
import pymupdf4llm

from src.config import EXTRACTED_DIR, RAW_DIR, ROOT


def extract_all() -> None:
    """Extract all PDFs in data/raw/ using pymupdf4llm with page_chunks=True."""
    EXTRACTED_DIR.mkdir(parents=True, exist_ok=True)
    for pdf_path in sorted(RAW_DIR.glob("*.pdf")):
        doc_id = pdf_path.stem.strip().zfill(2)
        chunks = pymupdf4llm.to_markdown(str(pdf_path), page_chunks=True)
        parts = []
        for page_num, chunk in enumerate(chunks, start=1):
            text = chunk["text"]
            if not text.endswith("\n"):
                text = text + "\n"
            parts.append(f"<!-- page {page_num} -->\n{text}")
        out_path = EXTRACTED_DIR / f"{doc_id}.md"
        out_path.write_text("".join(parts), encoding="utf-8", newline="\n")
        print(f"Extracted {doc_id}: {len(chunks)} pages -> {out_path.relative_to(ROOT)}")


if __name__ == "__main__":
    extract_all()
