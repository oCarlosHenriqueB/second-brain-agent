"""
tests/test_ollama_provider.py

Unit tests for tools/ollama_provider.py.
The HTTP call (_call_ollama) is always mocked — no Ollama server needed.
"""

from __future__ import annotations

import json
from unittest.mock import patch

import pytest

from core.models import Flashcard
from tools import ollama_provider as op

PT_TEXT = (
    "Um agente de IA é um sistema capaz de perceber informações e tomar decisões. "
    "Os agentes modernos são compostos por um modelo de linguagem, memória e ferramentas."
)
LONG_PT_TEXT = PT_TEXT * 8  # ~210 words → full 8-card target

EN_TEXT = (
    "An AI agent is a system that can perceive information and make decisions. "
    "Modern agents are composed of a language model, memory and tools."
)


def cards_json(*pairs: tuple[str, str]) -> str:
    return json.dumps({"cards": [{"front": f, "back": b} for f, b in pairs]})


def numbered(start: int, n: int) -> list[tuple[str, str]]:
    return [(f"Pergunta {i}?", f"Resposta {i}.") for i in range(start, start + n)]


# ── Language detection ─────────────────────────────────────────────────────────

class TestDetectLanguage:
    def test_portuguese(self):
        assert op._detect_language(PT_TEXT) == "pt"

    def test_english(self):
        assert op._detect_language(EN_TEXT) == "en"

    def test_defaults_to_portuguese_when_unclear(self):
        assert op._detect_language("RAG LLM API") == "pt"


# ── Summarize ──────────────────────────────────────────────────────────────────

class TestSummarize:
    def test_uses_portuguese_prompt_for_portuguese_text(self):
        with patch.object(op, "_call_ollama", return_value=" - resumo ") as call:
            assert op.summarize(PT_TEXT) == "- resumo"
        prompt = call.call_args.args[0]
        assert "português do Brasil" in prompt
        assert PT_TEXT in prompt

    def test_uses_english_prompt_for_english_text(self):
        with patch.object(op, "_call_ollama", return_value="- summary") as call:
            op.summarize(EN_TEXT)
        assert "in English" in call.call_args.args[0]

    def test_empty_text_raises(self):
        with pytest.raises(ValueError):
            op.summarize("   ")


# ── Flashcards ─────────────────────────────────────────────────────────────────

class TestGenerateFlashcards:
    def test_requests_json_schema(self):
        with patch.object(op, "_call_ollama", return_value=cards_json(*numbered(1, 8))) as call:
            op.generate_flashcards(LONG_PT_TEXT)
        assert call.call_args.kwargs["schema"] == op.FLASHCARD_SCHEMA

    def test_full_reply_needs_one_call(self):
        with patch.object(op, "_call_ollama", return_value=cards_json(*numbered(1, 8))) as call:
            cards, markdown = op.generate_flashcards(LONG_PT_TEXT)
        assert call.call_count == 1
        assert len(cards) == 8
        assert "**8 cards**" in markdown

    def test_asks_again_for_missing_cards(self):
        replies = [cards_json(*numbered(1, 3)), cards_json(*numbered(4, 5))]
        with patch.object(op, "_call_ollama", side_effect=replies) as call:
            cards, _ = op.generate_flashcards(LONG_PT_TEXT)

        assert call.call_count == 2
        assert len(cards) == 8
        second_prompt = call.call_args_list[1].args[0]
        assert "exatamente 5 flashcards" in second_prompt
        assert "Pergunta 1?" in second_prompt  # existing questions listed to avoid repeats

    def test_duplicates_are_dropped(self):
        replies = [
            cards_json(("O que é RAG?", "x"), ("o que é  rag", "y")),
            cards_json(*numbered(1, 7)),
        ]
        with patch.object(op, "_call_ollama", side_effect=replies):
            cards, _ = op.generate_flashcards(LONG_PT_TEXT)
        fronts = [c.front for c in cards]
        assert fronts.count("O que é RAG?") == 1
        assert "o que é  rag" not in fronts
        assert len(cards) == 8

    def test_stops_after_max_attempts(self):
        with patch.object(op, "_call_ollama", return_value=cards_json(("Única?", "Sim."))) as call:
            cards, _ = op.generate_flashcards(LONG_PT_TEXT)
        assert call.call_count == 1 + op._MAX_EXTRA_ATTEMPTS
        assert cards == [Flashcard("Única?", "Sim.")]

    def test_extra_cards_are_trimmed_to_target(self):
        with patch.object(op, "_call_ollama", return_value=cards_json(*numbered(1, 11))):
            cards, _ = op.generate_flashcards(LONG_PT_TEXT)
        assert len(cards) == 8

    def test_empty_text_raises(self):
        with pytest.raises(ValueError):
            op.generate_flashcards("")


class TestSizing:
    @pytest.mark.parametrize("words, expected", [(10, 3), (111, 5), (160, 8), (1_000, 8), (1_500, 12), (5_000, 20)])
    def test_target_count(self, words, expected):
        assert op._target_count(words) == expected

    @pytest.mark.parametrize("words, expected", [(50, 3), (111, 3), (400, 10), (10_000, 12)])
    def test_max_bullets(self, words, expected):
        assert op._max_bullets(words) == expected

    def test_summary_prompt_carries_bullet_limit(self):
        with patch.object(op, "_call_ollama", return_value="- x") as call:
            op.summarize(PT_TEXT)
        assert "no máximo 3 tópicos" in call.call_args.args[0]


# ── Parsing ────────────────────────────────────────────────────────────────────

class TestParseCards:
    def test_parses_json(self):
        assert op._parse_cards(cards_json(("Q?", "A."))) == [Flashcard("Q?", "A.")]

    def test_skips_incomplete_items(self):
        raw = json.dumps({"cards": [{"front": "Q?"}, {"front": "Q2?", "back": "A2."}]})
        assert op._parse_cards(raw) == [Flashcard("Q2?", "A2.")]

    def test_falls_back_to_markdown(self):
        raw = "**Q:** O que é IA?\n**A:** Inteligência artificial."
        assert op._parse_cards(raw) == [Flashcard("O que é IA?", "Inteligência artificial.")]

    def test_garbage_returns_empty(self):
        assert op._parse_cards("não sei") == []
