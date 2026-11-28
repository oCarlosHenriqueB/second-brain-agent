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
    For Markdown, a leading YAML frontmatter block (e.g. from Obsidian Web
    Clipper: title, source URL, tags) is removed — it is metadata, not content.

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
    if path.suffix.lower() == ".md":
        content = strip_frontmatter(content)

    if not content.strip():
        raise ValueError(f"File is empty: {path}")

    return content


def strip_frontmatter(text: str) -> str:
    """Remove a leading '---' YAML block, if the text starts with one."""
    if not text.startswith("---"):
        return text
    lines = text.splitlines(keepends=True)
    if lines[0].strip() != "---":
        return text
    for i, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            return "".join(lines[i + 1:]).lstrip("\n")
    return text  # no closing marker: leave untouched
