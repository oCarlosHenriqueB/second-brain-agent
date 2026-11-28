"""
ingestion — input adapters, one module per source type.

load() picks the loader from the file extension:
    .pdf          → ingestion/pdf.py
    anything else → ingestion/text.py (plain text: .txt, .md, ...)

All loaders share the same shape: load(path, ...) -> str.
"""

from __future__ import annotations

from pathlib import Path

from ingestion import pdf, text


def load(path: str | Path, pages: str | None = None) -> str:
    """
    Load ``path`` with the loader that matches its extension.

    Args:
        path:  Input file.
        pages: Page selection, PDF only (e.g. "1-5"). Passing it for a
               non-PDF raises ValueError instead of being silently ignored.

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If the file is empty/unreadable or ``pages`` is used with a non-PDF.
    """
    path = Path(path)
    if path.suffix.lower() == ".pdf":
        return pdf.load(path, pages=pages)
    if pages:
        raise ValueError("--pages only works with PDF files.")
    return text.load(path)
