"""
tests/test_pipeline.py

Unit tests for core/pipeline.py.
All LLM calls and writers are mocked — no network or filesystem side effects.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from core.models import ProcessResult
from core.pipeline import run
from core.writer import BaseWriter


# ── Helpers ────────────────────────────────────────────────────────────────────

SAMPLE_TEXT = (
    "Retrieval-Augmented Generation (RAG) combines a retrieval system with "
    "a language model. Instead of relying solely on parametric knowledge, "
    "the model queries an external knowledge base at inference time, "
    "improving factual accuracy and reducing hallucinations."
)

SAMPLE_MARKDOWN = (
    "**Q:** What is RAG?\n**A:** A technique combining retrieval and generation.\n\n"
    "**Q:** Why use RAG?\n**A:** To reduce hallucinations and improve accuracy.\n"
)


class SpyWriter(BaseWriter):
    """Writer that captures what was written without touching the filesystem."""

    def __init__(self):
        self.received: ProcessResult | None = None

    def write(self, result: ProcessResult) -> None:
        self.received = result


def _mock_flashcard():
    card = MagicMock()
    card.front = "What is RAG?"
    card.back = "A technique combining retrieval and generation."
    return card


# ── Tests ──────────────────────────────────────────────────────────────────────

@patch("core.pipeline.generate_flashcards")
@patch("core.pipeline.summarize")
def test_run_returns_process_result(mock_summarize, mock_flashcards, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    mock_summarize.return_value = "RAG combines retrieval with generation."
    mock_flashcards.return_value = ([_mock_flashcard()], SAMPLE_MARKDOWN)

    writer = SpyWriter()
    result = run(text=SAMPLE_TEXT, topic="RAG", writer=writer, source="artigo.txt")

    assert isinstance(result, ProcessResult)


@patch("core.pipeline.generate_flashcards")
@patch("core.pipeline.summarize")
def test_run_calls_writer(mock_summarize, mock_flashcards, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    mock_summarize.return_value = "RAG combines retrieval with generation."
    mock_flashcards.return_value = ([_mock_flashcard()], SAMPLE_MARKDOWN)

    writer = SpyWriter()
    result = run(text=SAMPLE_TEXT, topic="RAG", writer=writer, source="artigo.txt")

    assert writer.received is result


@patch("core.pipeline.generate_flashcards")
@patch("core.pipeline.summarize")
def test_run_result_contains_topic_and_source(mock_summarize, mock_flashcards, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    mock_summarize.return_value = "RAG combines retrieval with generation."
    mock_flashcards.return_value = ([_mock_flashcard()], SAMPLE_MARKDOWN)

    writer = SpyWriter()
    result = run(text=SAMPLE_TEXT, topic="RAG", writer=writer, source="artigo.txt")

    assert result.topic == "RAG"
    assert result.source == "artigo.txt"


@patch("core.pipeline.generate_flashcards")
@patch("core.pipeline.summarize")
def test_run_summary_word_count(mock_summarize, mock_flashcards, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    mock_summarize.return_value = "RAG combines retrieval with generation."
    mock_flashcards.return_value = ([_mock_flashcard()], SAMPLE_MARKDOWN)

    writer = SpyWriter()
    result = run(text=SAMPLE_TEXT, topic="RAG", writer=writer)

    assert result.summary.word_count == len("RAG combines retrieval with generation.".split())


@patch("core.pipeline.generate_flashcards")
@patch("core.pipeline.summarize")
def test_run_flashcard_count(mock_summarize, mock_flashcards, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    mock_summarize.return_value = "RAG combines retrieval with generation."
    mock_flashcards.return_value = ([_mock_flashcard(), _mock_flashcard()], SAMPLE_MARKDOWN)

    writer = SpyWriter()
    result = run(text=SAMPLE_TEXT, topic="RAG", writer=writer)

    assert result.flashcards.count == 2


def test_run_raises_on_empty_text(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    writer = SpyWriter()

    with pytest.raises(ValueError, match="must not be empty"):
        run(text="", topic="RAG", writer=writer)


def test_run_raises_on_whitespace_text(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    writer = SpyWriter()

    with pytest.raises(ValueError, match="must not be empty"):
        run(text="   ", topic="RAG", writer=writer)


@patch("core.pipeline.generate_flashcards")
@patch("core.pipeline.summarize")
def test_pipeline_does_not_import_anthropic(mock_summarize, mock_flashcards, monkeypatch):
    """Guarantee Rule #5: core/pipeline.py must not import any LLM SDK."""
    import importlib
    import core.pipeline as pipeline_module

    sdk_names = {"anthropic", "openai", "ollama"}
    imported = {name for name in dir(pipeline_module) if name in sdk_names}
    assert not imported, f"core/pipeline.py imported LLM SDK(s): {imported}"
