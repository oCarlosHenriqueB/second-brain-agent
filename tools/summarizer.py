"""
tools/summarizer.py

Public entry point for text summarization.
Routes to the correct provider based on the LLM_PROVIDER environment variable.

Providers:
    ollama     → tools/ollama_provider.py     (default, free, local)
    anthropic  → tools/anthropic_provider.py  (requires ANTHROPIC_API_KEY)
    mock       → tools/mock_provider.py       (tests and CI)

core/pipeline.py imports only this module — it never knows which provider runs.
"""

from __future__ import annotations

import os


def summarize(text: str) -> str:
    """
    Summarize ``text`` using the configured LLM provider.

    Provider is selected via the LLM_PROVIDER environment variable.
    Defaults to 'ollama' if not set.

    Args:
        text: The input text to summarize.

    Returns:
        A string containing the generated summary.

    Raises:
        ValueError: If text is empty or provider is unknown.
    """
    provider = os.getenv("LLM_PROVIDER", "ollama").lower()

    if provider == "anthropic":
        from tools.anthropic_provider import summarize as _fn
    elif provider == "mock":
        from tools.mock_provider import summarize as _fn
    elif provider == "ollama":
        from tools.ollama_provider import summarize as _fn
    else:
        raise ValueError(
            f"Unknown LLM_PROVIDER: '{provider}'. "
            "Valid options: ollama, anthropic, mock."
        )

    return _fn(text)


def _build_user_message(text: str, *, bullet_points: bool) -> str:
    """Kept for backward compatibility with existing tests."""
    instruction = (
        "Summarize the following text as a bullet-point list."
        if bullet_points
        else "Summarize the following text."
    )
    return f"{instruction}\n\n---\n\n{text}"
