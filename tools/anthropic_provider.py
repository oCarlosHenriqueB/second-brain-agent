"""
tools/anthropic_provider.py

Anthropic Claude implementation of SummarizeProvider and FlashcardProvider.
Requires: ANTHROPIC_API_KEY environment variable.

This module is selected when LLM_PROVIDER=anthropic.
"""

from __future__ import annotations

import os
import re

import anthropic

from core.models import Flashcard

# ── Constants ──────────────────────────────────────────────────────────────────

DEFAULT_MODEL = "claude-3-5-haiku-20241022"
DEFAULT_MAX_TOKENS_SUMMARY = 1024
DEFAULT_MAX_TOKENS_FLASHCARDS = 2048

_THRESHOLDS = [(1_500, 8), (5_000, 12)]
_LONG_COUNT = 20

SUMMARY_SYSTEM_PROMPT = (
    "You are a concise summarization assistant. "
    "When given a text, return only the summary — no preamble, no commentary. "
    "Preserve the key facts, main arguments, and important details. "
    "Match the language of the input text."
)

FLASHCARD_SYSTEM_PROMPT = (
    "You are a study-material expert. "
    "When given a text, generate flashcards that cover the most important concepts. "
    "Rules:\n"
    "- Each flashcard has a FRONT (question or term) and a BACK (answer or definition).\n"
    "- Be concise: front ≤ 15 words, back ≤ 40 words.\n"
    "- Prefer questions that test understanding, not just recall.\n"
    "- Match the language of the input text.\n"
    "- Output ONLY the flashcards in this exact Markdown format, with no extra text:\n\n"
    "## Flashcards\n\n"
    "**Q:** <question>\n"
    "**A:** <answer>\n\n"
    "... and so on."
)


# ── Summarize ──────────────────────────────────────────────────────────────────

def summarize(text: str) -> str:
    """Summarize ``text`` using the Anthropic Messages API."""
    if not text or not text.strip():
        raise ValueError("Input text must not be empty.")

    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    response = client.messages.create(
        model=DEFAULT_MODEL,
        max_tokens=DEFAULT_MAX_TOKENS_SUMMARY,
        system=SUMMARY_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": f"Summarize the following text.\n\n---\n\n{text}"}],
    )
    return response.content[0].text.strip()


# ── Flashcards ─────────────────────────────────────────────────────────────────

def generate_flashcards(text: str) -> tuple[list[Flashcard], str]:
    """Generate flashcards from ``text`` using the Anthropic Messages API."""
    if not text or not text.strip():
        raise ValueError("Input text must not be empty.")

    word_count = len(text.split())
    target_count = _target_count(word_count)

    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    response = client.messages.create(
        model=DEFAULT_MODEL,
        max_tokens=DEFAULT_MAX_TOKENS_FLASHCARDS,
        system=FLASHCARD_SYSTEM_PROMPT,
        messages=[{
            "role": "user",
            "content": f"Generate exactly {target_count} flashcards for the following text.\n\n---\n\n{text}",
        }],
    )

    raw = response.content[0].text.strip()
    cards = _parse_markdown(raw)
    return cards, _format_markdown(cards, word_count, target_count)


# ── Helpers ────────────────────────────────────────────────────────────────────

def _target_count(word_count: int) -> int:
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


def _format_markdown(cards: list[Flashcard], word_count: int, target_count: int) -> str:
    size = "short" if word_count < 1_500 else "medium" if word_count < 5_000 else "long"
    lines = [
        "## Flashcards\n",
        f"> **{len(cards)} cards** · {size} text ({word_count:,} words) · target: {target_count}\n",
    ]
    for i, card in enumerate(cards, start=1):
        lines.append(f"\n### Card {i}\n")
        lines.append(f"**Q:** {card.front}\n**A:** {card.back}")
    return "\n".join(lines)
