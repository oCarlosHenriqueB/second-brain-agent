"""
core/writer.py

Output adapters for persisting ProcessResult.

Rules (ARCHITECTURE.md):
- BaseWriter defines the contract — pipeline depends only on this abstraction.
- Concrete writers (FileWriter, ObsidianWriter, etc.) implement the contract.
- pipeline.py never imports a concrete writer directly.

Writers:
    FileWriter      → outputs/summary.md + outputs/flashcards.md
    ObsidianWriter  → {vault}/{topic}/{topic} — Resumo.md + {vault}/{topic}/{topic} — Flashcards.md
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
        self.summary_path = self.output_dir / "summary.md"
        self.flashcards_path = self.output_dir / "flashcards.md"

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
        self.summary_path.write_text(content, encoding="utf-8")

    def _write_flashcards(self, result: ProcessResult) -> None:
        content = (
            f"# Flashcards — {result.topic}\n\n"
            f"> Source: `{result.source}` · Generated: {result.created_at.strftime('%Y-%m-%d %H:%M')}\n\n"
            "---\n\n"
            f"{result.flashcards.markdown}\n"
        )
        self.flashcards_path.write_text(content, encoding="utf-8")


class ObsidianWriter(BaseWriter):
    """
    Writes summary and flashcards as Markdown files directly into an Obsidian vault.

    Output structure:
        {vault_path}/{topic}/{topic} — Resumo.md
        {vault_path}/{topic}/{topic} — Flashcards.md

    File names carry the topic so notes stay distinct in Obsidian's quick switcher,
    search and [[links]]. Each note links to the other and has YAML frontmatter
    compatible with Obsidian's metadata panel.
    Configure via OBSIDIAN_VAULT_PATH in .env.
    """

    def __init__(self, vault_path: str | Path, topic: str) -> None:
        name = _safe_folder_name(topic)
        self.note_dir = Path(vault_path) / name
        self.summary_name = f"{name} — Resumo"
        self.flashcards_name = f"{name} — Flashcards"
        self.summary_path = self.note_dir / f"{self.summary_name}.md"
        self.flashcards_path = self.note_dir / f"{self.flashcards_name}.md"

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
            title=f"{result.topic} — Resumo",
            tags=["second-brain", "summary"],
            result=result,
        )
        link = f"\n\n---\nFlashcards: [[{self.flashcards_name}]]\n"
        content = frontmatter + result.summary.text + link
        self.summary_path.write_text(content, encoding="utf-8")

    def _write_flashcards(self, result: ProcessResult) -> None:
        frontmatter = self._frontmatter(
            title=f"{result.topic} — Flashcards",
            tags=["second-brain", "flashcards"],
            result=result,
        )
        link = f"\n\n---\nResumo: [[{self.summary_name}]]\n"
        content = frontmatter + result.flashcards.markdown + link
        self.flashcards_path.write_text(content, encoding="utf-8")
