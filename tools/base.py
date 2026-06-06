"""
tools/base.py

LLMProvider Protocol — the shared contract for all provider implementations.

Rules:
- This file defines the interface only. No logic, no SDK imports.
- All providers (anthropic, ollama, mock) must satisfy this Protocol.
- Compliance is structural (duck typing) — providers do not inherit from this class.
- tools/summarizer.py and tools/flashcard_generator.py depend on this contract,
  not on any concrete provider.

Importing from core/models.py (neutral location) avoids circular imports
between tools/base.py and tools/flashcard_generator.py.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from core.models import Flashcard


@runtime_checkable
class SummarizeProvider(Protocol):
    """Contract for any module that implements text summarization."""

    def summarize(self, text: str) -> str:
        """Return a summary of ``text``."""
        ...


@runtime_checkable
class FlashcardProvider(Protocol):
    """Contract for any module that implements flashcard generation."""

    def generate_flashcards(self, text: str) -> tuple[list[Flashcard], str]:
        """Return a list of Flashcard objects and a Markdown string."""
        ...
