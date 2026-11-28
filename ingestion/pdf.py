"""
ingestion/pdf.py

PDF loader. Extracts the text layer of a PDF and returns it as a string,
ready to be passed to the pipeline.

Same interface as ingestion/text.py:
    load(path, pages=None) -> str

Limitations:
    Scanned PDFs (images only, no text layer) have nothing to extract;
    they raise ValueError with a hint. OCR is out of scope for V3.
"""

from __future__ import annotations

import re
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PdfReadError


def load(path: str | Path, pages: str | None = None) -> str:
    """
    Read a PDF and return its text.

    Args:
        path:  Path to the .pdf file.
        pages: Optional 1-based page selection, e.g. "1-5", "3", "1-3,7,10-12".

    Returns:
        The extracted text, one block per page.

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If the PDF can't be read, is password-protected, the page
                    selection is invalid, or no text could be extracted.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")

    try:
        reader = PdfReader(path)
        if reader.is_encrypted and not reader.decrypt(""):
            raise ValueError(f"PDF is password-protected: {path}")
        total = len(reader.pages)
    except PdfReadError as e:
        raise ValueError(f"Could not read PDF {path}: {e}") from e

    indexes = parse_pages(pages, total) if pages else range(total)
    texts = [_clean(reader.pages[i].extract_text() or "") for i in indexes]
    content = "\n\n".join(t for t in texts if t)

    if not content.strip():
        raise ValueError(
            f"No text found in {path}. "
            "It is probably a scanned PDF (images only); OCR is not supported yet."
        )
    return content


def parse_pages(spec: str, total: int) -> list[int]:
    """
    Turn a 1-based selection like "1-3,7" into sorted 0-based page indexes.

    Raises:
        ValueError: If the selection is malformed or outside 1..total.
    """
    selected: set[int] = set()
    for part in spec.replace(" ", "").split(","):
        if not part:
            continue
        match = re.fullmatch(r"(\d+)(?:-(\d+))?", part)
        if not match:
            raise ValueError(f"Invalid page selection '{spec}'. Use e.g. 1-5 or 1-3,7.")
        start = int(match.group(1))
        end = int(match.group(2) or start)
        if start < 1 or end < start or end > total:
            raise ValueError(f"Pages '{part}' out of range: this PDF has {total} pages.")
        selected.update(range(start - 1, end))
    if not selected:
        raise ValueError(f"Invalid page selection '{spec}'. Use e.g. 1-5 or 1-3,7.")
    return sorted(selected)


def _clean(text: str) -> str:
    """Undo common PDF extraction artefacts without changing the content."""
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)            # hyphenated line breaks
    text = re.sub(r"[ \t]+", " ", text)                       # repeated spaces
    lines = [line.strip() for line in text.splitlines()]
    lines = [line for line in lines if not re.fullmatch(r"\d{1,4}", line)]  # bare page numbers
    text = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", text).strip()
