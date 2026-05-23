"""
src/shared/pdf.py
PDF text extraction using PyMuPDF (fitz).
Handles errors gracefully so the pipeline keeps running if one PDF is bad.
"""
from __future__ import annotations

from pathlib import Path

from src.shared.logger import get_logger

log = get_logger(__name__)


def extract_text(pdf_path: str | Path) -> str:
    """
    Extract plain text from a PDF file.
    Returns an empty string on failure rather than raising, so callers
    can decide whether to skip or abort.
    """
    import fitz  # PyMuPDF — imported lazily so the module loads without it

    path = Path(pdf_path)
    log.debug(f"Extracting PDF: {path.name}")

    if not path.exists():
        log.warning(f"PDF not found: {path}")
        return ""

    try:
        doc = fitz.open(str(path))
        pages = [page.get_text() for page in doc]
        doc.close()
        text = "\n\n".join(pages).strip()
        log.debug(f"Extracted {len(text):,} chars from {path.name} ({len(pages)} pages)")
        return text
    except Exception as exc:
        log.warning(f"Failed to extract {path.name}: {exc}")
        return ""