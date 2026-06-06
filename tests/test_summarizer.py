"""
tests/test_summarizer.py

Unit tests for tools/summarizer.py (router).
Uses LLM_PROVIDER=mock — no API calls, no network.
"""

import os

import pytest

from tools.summarizer import _build_user_message, summarize

SAMPLE_TEXT = (
    "Artificial intelligence is transforming industries worldwide. "
    "From healthcare to finance, AI systems are automating tasks, "
    "improving decision-making, and unlocking new capabilities. "
    "However, challenges around ethics, bias, and regulation remain."
)


# ── Tests: summarize() via mock provider ──────────────────────────────────────

def test_summarize_returns_string(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    result = summarize(SAMPLE_TEXT)
    assert isinstance(result, str)
    assert len(result) > 0


def test_summarize_returns_mock_content(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    result = summarize(SAMPLE_TEXT)
    assert "[MOCK SUMMARY]" in result


def test_summarize_raises_on_empty_text(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    with pytest.raises(ValueError, match="must not be empty"):
        summarize("")


def test_summarize_raises_on_whitespace_only(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    with pytest.raises(ValueError, match="must not be empty"):
        summarize("   ")


def test_summarize_raises_on_unknown_provider(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "unknown_xyz")
    with pytest.raises(ValueError, match="Unknown LLM_PROVIDER"):
        summarize(SAMPLE_TEXT)


# ── Tests: _build_user_message() ──────────────────────────────────────────────

def test_build_user_message_includes_text():
    msg = _build_user_message(SAMPLE_TEXT, bullet_points=False)
    assert SAMPLE_TEXT in msg


def test_build_user_message_bullet_points():
    msg = _build_user_message(SAMPLE_TEXT, bullet_points=True)
    assert "bullet" in msg.lower()


def test_build_user_message_no_bullet_points():
    msg = _build_user_message(SAMPLE_TEXT, bullet_points=False)
    assert "bullet" not in msg.lower()
