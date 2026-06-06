"""
tests/test_flashcard_generator.py

Unit tests for tools/flashcard_generator.py.
API calls are mocked — no real network requests are made.
"""

from unittest.mock import MagicMock, patch

import pytest

from tools.flashcard_generator import (
    Flashcard,
    _count_words,
    _parse_markdown,
    _target_flashcard_count,
    generate_flashcards,
)


# ── Fixtures ───────────────────────────────────────────────────────────────────

SAMPLE_MARKDOWN = """\
## Flashcards

**Q:** What is machine learning?
**A:** A branch of AI where systems learn from data to improve performance over time.

**Q:** What is supervised learning?
**A:** A type of ML where the model trains on labeled input-output pairs.

**Q:** What is overfitting?
**A:** When a model learns training data too well and performs poorly on new data.
"""


def _mock_response(text: str) -> MagicMock:
    block = MagicMock()
    block.text = text
    response = MagicMock()
    response.content = [block]
    return response


def _text_of(word_count: int) -> str:
    return ("word " * word_count).strip()


# ── Tests: _count_words ────────────────────────────────────────────────────────

def test_count_words_basic():
    assert _count_words("hello world foo") == 3


def test_count_words_single():
    assert _count_words("hello") == 1


# ── Tests: _target_flashcard_count ────────────────────────────────────────────

@pytest.mark.parametrize("word_count,expected", [
    (100,   8),    # short
    (1_499, 8),    # just below medium threshold
    (1_500, 12),   # medium
    (4_999, 12),   # just below long threshold
    (5_000, 20),   # long
    (10_000, 20),  # very long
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


# ── Tests: Flashcard ───────────────────────────────────────────────────────────

def test_flashcard_to_markdown():
    card = Flashcard(front="What is X?", back="X is Y.")
    md = card.to_markdown()
    assert "**Q:** What is X?" in md
    assert "**A:** X is Y." in md


def test_flashcard_strips_whitespace():
    card = Flashcard(front="  Q  ", back="  A  ")
    assert card.front == "Q"
    assert card.back == "A"


# ── Tests: generate_flashcards ─────────────────────────────────────────────────

@patch("tools.flashcard_generator.anthropic.Anthropic")
def test_generate_flashcards_returns_tuple(mock_anthropic, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    mock_anthropic.return_value.messages.create.return_value = _mock_response(SAMPLE_MARKDOWN)

    cards, markdown = generate_flashcards(_text_of(500))

    assert isinstance(cards, list)
    assert isinstance(markdown, str)
    assert len(cards) == 3


@patch("tools.flashcard_generator.anthropic.Anthropic")
def test_generate_flashcards_short_text_requests_8(mock_anthropic, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    mock_client = mock_anthropic.return_value
    mock_client.messages.create.return_value = _mock_response(SAMPLE_MARKDOWN)

    generate_flashcards(_text_of(500))  # short text

    call_args = mock_client.messages.create.call_args
    user_content = call_args.kwargs["messages"][0]["content"]
    assert "8" in user_content


@patch("tools.flashcard_generator.anthropic.Anthropic")
def test_generate_flashcards_long_text_requests_20(mock_anthropic, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    mock_client = mock_anthropic.return_value
    mock_client.messages.create.return_value = _mock_response(SAMPLE_MARKDOWN)

    generate_flashcards(_text_of(6_000))  # long text

    call_args = mock_client.messages.create.call_args
    user_content = call_args.kwargs["messages"][0]["content"]
    assert "20" in user_content


@patch("tools.flashcard_generator.anthropic.Anthropic")
def test_generate_flashcards_markdown_contains_header(mock_anthropic, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    mock_anthropic.return_value.messages.create.return_value = _mock_response(SAMPLE_MARKDOWN)

    _, markdown = generate_flashcards(_text_of(500))

    assert "## Flashcards" in markdown


def test_generate_flashcards_raises_on_empty(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")

    with pytest.raises(ValueError, match="must not be empty"):
        generate_flashcards("")


def test_generate_flashcards_raises_on_whitespace(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")

    with pytest.raises(ValueError, match="must not be empty"):
        generate_flashcards("   ")
