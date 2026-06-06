"""
tools/flashcard_generator.py

Public entry point for flashcard generation.
Routes to the correct provider based on the LLM_PROVIDER environment variable.

Providers:
    ollama     → tools/ollama_provider.py     (default, free, local)
    anthropic  → tools/anthropic_provider.py  (requires ANTHROPIC_API_KEY)
    mock       → tools/mock_provider.py       (tests and CI)

core/pipeline.py imports only this module — it never knows which provider runs.

Note: Flashcard is re-exported from core.models for backward compatibility
with any code that previously imported it from this module.
"""

from __future__ import annotations

import os
import re

from core.models import Flashcard  # single source of truth

# Re-export for backward compatibility
__all__ = ["Flashcard", "generate_flashcards", "_count_words", "_target_flashcard_count", "_parse_markdown"]

_THRESHOLDS = [(1_500, 8), (5_000, 12)]
_LONG_COUNT = 20


def generate_flashcards(text: str) -> tuple[list[Flashcard], str]:
    """
    Generate flashcards from ``text`` using the configured LLM provider.

    Provider is selected via the LLM_PROVIDER environment variable.
    Defaults to 'ollama' if not set.

    Args:
        text: The input text to generate flashcards from.

    Returns:
        A tuple of (list[Flashcard], markdown_string).

    Raises:
        ValueError: If text is empty or provider is unknown.
    """
    provider = os.getenv("LLM_PROVIDER", "ollama").lower()

    if provider == "anthropic":
        from tools.anthropic_provider import generate_flashcards as _fn
    elif provider == "mock":
        from tools.mock_provider import generate_flashcards as _fn
    elif provider == "ollama":
        from tools.ollama_provider import generate_flashcards as _fn
    else:
        raise ValueError(
            f"Unknown LLM_PROVIDER: '{provider}'. "
            "Valid options: ollama, anthropic, mock."
        )

    return _fn(text)


# ── Helpers preserved for backward compatibility with existing tests ───────────

def _count_words(text: str) -> int:
    return len(text.split())


def _target_flashcard_count(word_count: int) -> int:
    for threshold, count in _THRESHOLDS:
        if word_count < threshold:
            return count
    return _LONG_COUNT


def _parse_markdown(raw: str) -> list[Flashcard]:
    pattern = re.compile(
        r"\*\*Q:\*\*\s*(.+?)\s*\n\s*\*\*A:\*\*\s*(.+?)(?=\n\s*\*\*Q:\*\*|\Z)",
        re.DOTALL,
    )
    return [Flashcard(front=q.strip(), back=a.strip()) for q, a in pattern.findall(raw)]
