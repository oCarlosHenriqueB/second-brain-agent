"""
tests/test_summarizer.py

Unit tests for tools/summarizer.py.
API calls are mocked — no real network requests are made.
"""

from unittest.mock import MagicMock, patch

import pytest

from tools.summarizer import _build_user_message, summarize


# ── Fixtures ───────────────────────────────────────────────────────────────────

SAMPLE_TEXT = (
    "Artificial intelligence is transforming industries worldwide. "
    "From healthcare to finance, AI systems are automating tasks, "
    "improving decision-making, and unlocking new capabilities. "
    "However, challenges around ethics, bias, and regulation remain."
)


def _mock_response(summary_text: str) -> MagicMock:
    """Build a mock that mimics an Anthropic Messages API response."""
    content_block = MagicMock()
    content_block.text = summary_text

    response = MagicMock()
    response.content = [content_block]
    return response


# ── Tests: summarize() ─────────────────────────────────────────────────────────

@patch("tools.summarizer.anthropic.Anthropic")
def test_summarize_returns_string(mock_anthropic, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    mock_anthropic.return_value.messages.create.return_value = _mock_response(
        "AI is reshaping industries, with ongoing ethical challenges."
    )

    result = summarize(SAMPLE_TEXT)

    assert isinstance(result, str)
    assert len(result) > 0


@patch("tools.summarizer.anthropic.Anthropic")
def test_summarize_strips_whitespace(mock_anthropic, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    mock_anthropic.return_value.messages.create.return_value = _mock_response(
        "  Summary with extra spaces.  "
    )

    result = summarize(SAMPLE_TEXT)

    assert result == "Summary with extra spaces."


@patch("tools.summarizer.anthropic.Anthropic")
def test_summarize_bullet_points_flag(mock_anthropic, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    mock_client = mock_anthropic.return_value
    mock_client.messages.create.return_value = _mock_response("- AI transforms industries.")

    summarize(SAMPLE_TEXT, bullet_points=True)

    call_args = mock_client.messages.create.call_args
    user_content = call_args.kwargs["messages"][0]["content"]
    assert "bullet" in user_content.lower()


def test_summarize_raises_on_empty_text(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")

    with pytest.raises(ValueError, match="must not be empty"):
        summarize("")


def test_summarize_raises_on_whitespace_only(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")

    with pytest.raises(ValueError, match="must not be empty"):
        summarize("   ")


# ── Tests: _build_user_message() ───────────────────────────────────────────────

def test_build_user_message_includes_text():
    msg = _build_user_message(SAMPLE_TEXT, bullet_points=False)
    assert SAMPLE_TEXT in msg


def test_build_user_message_bullet_points():
    msg = _build_user_message(SAMPLE_TEXT, bullet_points=True)
    assert "bullet" in msg.lower()


def test_build_user_message_no_bullet_points():
    msg = _build_user_message(SAMPLE_TEXT, bullet_points=False)
    assert "bullet" not in msg.lower()
