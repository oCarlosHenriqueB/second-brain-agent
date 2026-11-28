"""
core/writer.py

Output adapters for persisting ProcessResult.

Rules (ARCHITECTURE.md):
- BaseWriter defines the contract — pipeline depends only on this abstraction.
- Concrete writers (FileWriter, ObsidianWriter, etc.) implement the contract.
- pipeline.py never imports a concrete writer directly.

Writers:
    FileWriter      → outputs/summary.md + outputs/flashcards.md
    ObsidianWriter  → {vault}/{topic}/summary.md + {vault}/{topic}/flashcards.md
"""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from pathlib import Path

from core.models import ProcessResult

# Characters not allowed in folder names on macOS/Windows or in Obsidian links.
_UNSAFE_PATH_CHARS = re.compile(r'[\\/:*?"<>|#^\[\]]')


def _safe_folder_name(topic: str) -> str:
    """Turn a topic into a single, safe folder name (no nesting, no traversal)."""
    name = _UNSAFE_PATH_CHARS.sub("-", topic).strip().strip(".").strip()
    return name or "Unknown"


def _yaml_str(value: str) -> str:
    """Quote a string for YAML. JSON strings are valid YAML double-quoted scalars."""
    return json.dumps(value, ensure_ascii=False)


class BaseWriter(ABC):
    """Abstract output adapter. All writers must implement write()."""

    @abstractmethod
    def write(self, result: ProcessResult) -> None:
        """Persist a ProcessResult in whatever medium this writer targets."""


class FileWriter(BaseWriter):
    """
    Writes summary and flashcards as Markdown files to a local directory.

    Output:
        <output_dir>/summary.md
        <output_dir>/flashcards.md
    """

    def __init__(self, output_dir: str | Path = "outputs") -> None:
        self.output_dir = Path(output_dir)

    def write(self, result: ProcessResult) -> None:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self._write_summary(result)
        self._write_flashcards(result)

    def _write_summary(self, result: ProcessResult) -> None:
        content = (
            f"# Summary — {result.topic}\n\n"
            f"> Source: `{result.source}` · Generated: {result.created_at.strftime('%Y-%m-%d %H:%M')}\n\n"
            "---\n\n"
            f"{result.summary.text}\n"
        )
        (self.output_dir / "summary.md").write_text(content, encoding="utf-8")

    def _write_flashcards(self, result: ProcessResult) -> None:
        content = (
            f"# Flashcards — {result.topic}\n\n"
            f"> Source: `{result.source}` · Generated: {result.created_at.strftime('%Y-%m-%d %H:%M')}\n\n"
            "---\n\n"
            f"{result.flashcards.markdown}\n"
        )
        (self.output_dir / "flashcards.md").write_text(content, encoding="utf-8")


class ObsidianWriter(BaseWriter):
    """
    Writes summary and flashcards as Markdown files directly into an Obsidian vault.

    Output structure:
        {vault_path}/{topic}/summary.md
        {vault_path}/{topic}/flashcards.md

    Each file includes YAML frontmatter compatible with Obsidian's metadata panel.
    Configure via OBSIDIAN_VAULT_PATH in .env.
    """

    def __init__(self, vault_path: str | Path, topic: str) -> None:
        self.note_dir = Path(vault_path) / _safe_folder_name(topic)

    def write(self, result: ProcessResult) -> None:
        self.note_dir.mkdir(parents=True, exist_ok=True)
        self._write_summary(result)
        self._write_flashcards(result)

    def _frontmatter(self, title: str, tags: list[str], result: ProcessResult) -> str:
        date = result.created_at.strftime("%Y-%m-%d")
        tag_list = ", ".join(_yaml_str(t) for t in tags)
        return (
            "---\n"
            f"title: {_yaml_str(title)}\n"
            f"date: {date}\n"
            f"tags: [{tag_list}]\n"
            f"source: {_yaml_str(result.source)}\n"
            "---\n\n"
        )

    def _write_summary(self, result: ProcessResult) -> None:
        frontmatter = self._frontmatter(
            title=f"Summary — {result.topic}",
            tags=["second-brain", "summary"],
            result=result,
        )
        content = frontmatter + result.summary.text + "\n"
        (self.note_dir / "summary.md").write_text(content, encoding="utf-8")

    def _write_flashcards(self, result: ProcessResult) -> None:
        frontmatter = self._frontmatter(
            title=f"Flashcards — {result.topic}",
            tags=["second-brain", "flashcards"],
            result=result,
        )
        content = frontmatter + result.flashcards.markdown + "\n"
        (self.note_dir / "flashcards.md").write_text(content, encoding="utf-8")
