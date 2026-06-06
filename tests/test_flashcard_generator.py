"""
tests/test_flashcard_generator.py

Unit tests for tools/flashcard_generator.py (router).
Uses LLM_PROVIDER=mock — no API calls, no network.
"""

import pytest

from core.models import Flashcard
from tools.flashcard_generator import (
    _count_words,
    _parse_markdown,
    _target_flashcard_count,
    generate_flashcards,
)

SAMPLE_MARKDOWN = """\
## Flashcards

**Q:** What is machine learning?
**A:** A branch of AI where systems learn from data to improve performance over time.

**Q:** What is supervised learning?
**A:** A type of ML where the model trains on labeled input-output pairs.

**Q:** What is overfitting?
**A:** When a model learns training data too well and performs poorly on new data.
"""


def _text_of(word_count: int) -> str:
    return ("word " * word_count).strip()


# ── Tests: _count_words ────────────────────────────────────────────────────────

def test_count_words_basic():
    assert _count_words("hello world foo") == 3


def test_count_words_single():
    assert _count_words("hello") == 1


# ── Tests: _target_flashcard_count ────────────────────────────────────────────

@pytest.mark.parametrize("word_count,expected", [
    (100,    8),
    (1_499,  8),
    (1_500, 12),
    (4_999, 12),
    (5_000, 20),
    (10_000, 20),
])
def test_target_flashcard_count(word_count, expected):
    assert _target_flashcard_count(word_count) == expected


# ── Tests: _parse_markdown ─────────────────────────────────────────────────────

def test_parse_markdown_returns_flashcards():
    cards = _parse_markdown(SAMPLE_MARKDOWN)
    assert len(cards) == 3


def test_parse_markdown_correct_content():
    cards = _parse_markdown(SAMPLE_MARKDOWN)
    assert "machine learning" in cards[0].front.lower()
    assert "AI" in cards[0].back or "data" in cards[0].back


def test_parse_markdown_empty_string():
    assert _parse_markdown("") == []


def test_parse_markdown_no_valid_pairs():
    assert _parse_markdown("No flashcards here.") == []


# ── Tests: Flashcard (core.models) ────────────────────────────────────────────

def test_flashcard_to_markdown():
    card = Flashcard(front="What is X?", back="X is Y.")
    md = card.to_markdown()
    assert "**Q:** What is X?" in md
    assert "**A:** X is Y." in md


def test_flashcard_strips_whitespace():
    card = Flashcard(front="  Q  ", back="  A  ")
    assert card.front == "Q"
    assert card.back == "A"


# ── Tests: generate_flashcards() via mock provider ────────────────────────────

def test_generate_flashcards_returns_tuple(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    cards, markdown = generate_flashcards(_text_of(500))
    assert isinstance(cards, list)
    assert isinstance(markdown, str)


def test_generate_flashcards_returns_cards(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    cards, _ = generate_flashcards(_text_of(500))
    assert len(cards) > 0
    assert all(isinstance(c, Flashcard) for c in cards)


def test_generate_flashcards_raises_on_empty(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    with pytest.raises(ValueError, match="must not be empty"):
        generate_flashcards("")


def test_generate_flashcards_raises_on_whitespace(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    with pytest.raises(ValueError, match="must not be empty"):
        generate_flashcards("   ")
