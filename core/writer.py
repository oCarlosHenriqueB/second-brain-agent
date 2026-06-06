"""
core/writer.py

Output adapters for persisting ProcessResult.

Rules (ARCHITECTURE.md):
- BaseWriter defines the contract — pipeline depends only on this abstraction.
- Concrete writers (FileWriter, ObsidianWriter, etc.) implement the contract.
- pipeline.py never imports a concrete writer directly.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from core.models import ProcessResult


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
