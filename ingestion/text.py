"""
ingestion/text.py

Plain text file loader.
Returns the file content as a string, ready to be passed to the pipeline.

Future loaders (pdf.py, youtube.py, web.py) will follow the same interface:
    load(source: str | Path) -> str
"""

from __future__ import annotations

from pathlib import Path


def load(path: str | Path) -> str:
    """
    Read a plain text file and return its content.

    Args:
        path: Path to the .txt file.

    Returns:
        File content as a string.

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If the file is empty.
    """
    path = Path(path)

    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")

    content = path.read_text(encoding="utf-8")

    if not content.strip():
        raise ValueError(f"File is empty: {path}")

    return content
