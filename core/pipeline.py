"""
core/pipeline.py

Orchestrates the Second Brain Agent pipeline:
    text → Summary + FlashcardDeck → ProcessResult

Rules (ARCHITECTURE.md):
- No imports from cli/, api/, or any interface layer.
- No imports from anthropic, openai, or any LLM SDK (Rule #5).
- No knowledge of persistence — writer is injected (Rule #3).
- tools/ is the only layer allowed to call LLMs (Rule #1).
"""

from __future__ import annotations

from core.models import Flashcard, FlashcardDeck, ProcessResult, Summary
from core.writer import BaseWriter
from tools.flashcard_generator import generate_flashcards
from tools.flashcard_generator import Flashcard as ToolFlashcard
from tools.summarizer import summarize


def run(
    text: str,
    topic: str,
    writer: BaseWriter,
    *,
    source: str = "unknown",
) -> ProcessResult:
    """
    Run the full pipeline on a text input.

    Args:
        text:    The input text to process.
        topic:   Label for the content (used in output filenames and headers).
        writer:  Output adapter — decides how/where to persist results.
        source:  Human-readable origin of the text (e.g. filename or URL).

    Returns:
        ProcessResult containing summary and flashcards.

    Raises:
        ValueError: If text is empty.
    """
    if not text or not text.strip():
        raise ValueError("Input text must not be empty.")

    summary = _build_summary(text)
    flashcard_deck = _build_flashcard_deck(text)

    result = ProcessResult(
        topic=topic,
        source=source,
        summary=summary,
        flashcards=flashcard_deck,
    )

    writer.write(result)
    return result


# ── Private helpers ────────────────────────────────────────────────────────────

def _build_summary(text: str) -> Summary:
    summary_text = summarize(text)
    return Summary(
        text=summary_text,
        word_count=len(summary_text.split()),
    )


def _build_flashcard_deck(text: str) -> FlashcardDeck:
    tool_cards, markdown = generate_flashcards(text)
    cards = [
        Flashcard(front=c.front, back=c.back)
        for c in tool_cards
    ]
    return FlashcardDeck(cards=cards, markdown=markdown)
