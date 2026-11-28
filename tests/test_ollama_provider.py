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


# ── Long texts (chunking) ──────────────────────────────────────────────────────

def paragraphs(n: int, words_each: int) -> str:
    return "\n\n".join(" ".join(f"p{i}w{j}" for j in range(words_each)) for i in range(n))


class TestSplitChunks:
    def test_short_text_is_one_chunk(self):
        assert op._split_chunks("a b c", max_words=10) == ["a b c"]

    def test_splits_on_paragraphs(self):
        chunks = op._split_chunks(paragraphs(4, 30), max_words=70)
        assert len(chunks) == 2
        assert all(len(c.split()) <= 70 for c in chunks)
        assert chunks[0].startswith("p0w0") and chunks[1].startswith("p2w0")

    def test_huge_paragraph_is_cut_by_words(self):
        chunks = op._split_chunks(paragraphs(1, 250), max_words=100)
        assert [len(c.split()) for c in chunks] == [100, 100, 50]

    def test_no_words_lost(self):
        text = paragraphs(7, 45)
        chunks = op._split_chunks(text, max_words=100)
        assert " ".join(chunks).split() == text.split()


class TestSplitQuota:
    @pytest.mark.parametrize("total, weights, expected", [
        (8, [100], [8]),
        (12, [100, 100, 100], [4, 4, 4]),
        (20, [2000, 2000, 1000], [8, 8, 4]),
        (20, [2500, 2500, 1000], [9, 8, 3]),
        (8, [10, 10, 10], [3, 3, 2]),
    ])
    def test_shares_add_up(self, total, weights, expected):
        quotas = op._split_quota(total, weights)
        assert quotas == expected
        assert sum(quotas) == total


class TestLongTextFlow:
    @pytest.fixture
    def small_chunks(self, monkeypatch):
        monkeypatch.setattr(op, "_CHUNK_WORDS", 60)

    def test_summary_has_one_section_per_part(self, small_chunks):
        text = PT_TEXT * 2 + "\n\n" + PT_TEXT * 2  # ~120 words, 2 parts
        with patch.object(op, "_call_ollama", side_effect=["- a", "- b"]) as call:
            summary = op.summarize(text)
        assert call.call_count == 2
        assert summary == "## Parte 1/2\n\n- a\n\n## Parte 2/2\n\n- b"

    @pytest.fixture
    def small_windows(self, monkeypatch):
        monkeypatch.setattr(op, "_CARD_WINDOW_WORDS", 60)

    FOUR_WINDOWS = "\n\n".join([PT_TEXT * 2] * 4)  # ~240 words, 4 windows, target 8 → 2 each

    def test_flashcards_come_from_every_window(self, small_windows):
        replies = [cards_json(*numbered(1 + 2 * i, 2)) for i in range(4)]
        with patch.object(op, "_call_ollama", side_effect=replies) as call:
            cards, _ = op.generate_flashcards(self.FOUR_WINDOWS)
        assert call.call_count == 4
        assert len(cards) == 8
        assert "Pergunta 1?" in call.call_args_list[1].args[0]  # earlier cards listed to avoid repeats

    def test_each_window_asks_for_one_extra(self, small_windows):
        replies = [cards_json(*numbered(1 + 2 * i, 2)) for i in range(4)]
        with patch.object(op, "_call_ollama", side_effect=replies) as call:
            op.generate_flashcards(self.FOUR_WINDOWS)
        assert "exatamente 3 flashcards" in call.call_args_list[0].args[0]

    def test_a_window_cannot_take_a_later_windows_share(self, small_windows):
        greedy = cards_json(*numbered(1, 8))  # first window answers with 8 cards
        replies = [greedy] + [cards_json(*numbered(100 + 2 * i, 2)) for i in range(3)]
        with patch.object(op, "_call_ollama", side_effect=replies):
            cards, _ = op.generate_flashcards(self.FOUR_WINDOWS)
        fronts = [c.front for c in cards]
        assert fronts[:2] == ["Pergunta 1?", "Pergunta 2?"]
        assert "Pergunta 3?" not in fronts
        assert len(cards) == 8

    def test_shortfall_moves_to_the_next_window(self, small_windows):
        replies = [
            cards_json(*numbered(1, 1)),    # window 1: 1 of 2
            cards_json(*numbered(10, 3)),   # window 2: covers its 2 + the missing 1
            cards_json(*numbered(20, 2)),
            cards_json(*numbered(30, 2)),
        ]
        with patch.object(op, "_call_ollama", side_effect=replies) as call:
            cards, _ = op.generate_flashcards(self.FOUR_WINDOWS)
        assert call.call_count == 4  # no retries with several windows
        assert "exatamente 4 flashcards" in call.call_args_list[1].args[0]  # 3 missing + 1 extra
        assert len(cards) == 8


# ── Repeats ────────────────────────────────────────────────────────────────────

class TestNearDuplicates:
    @pytest.mark.parametrize("first, second", [
        ("O que é a diferença entre o seu cérebro e a IA?", "Diferença entre o seu cérebro e a IA?"),
        ("O que é a memória entre sessões?", "O que é a memória entre sessões no Cloud Code?"),
        ("Qual é o papel do LLM?", "Qual o papel do LLM"),
        ("Como funciona a memória entre sessões?", "Como funciona a memória entre sessões no Claude?"),
    ])
    def test_rephrased_question_is_a_repeat(self, first, second):
        merged = op._merge_unique([Flashcard(first, "x")], [Flashcard(second, "y")])
        assert len(merged) == 1

    @pytest.mark.parametrize("first, second", [
        ("O que é o Obsidian?", "O que é o Claude Code?"),
        ("O que é a fase clara?", "O que é a fase escura?"),
        ("Pergunta 1?", "Pergunta 2?"),
        ("O que é o Obsidian?", "Como o Obsidian organiza pastas?"),  # one shared word is not enough
        # topic words in every question must not make them repeats (regression)
        ("O que é um agente de IA?", "Qual é a diferença entre um agente de IA e um chatbot?"),
        ("O que é um agente de IA?", "Qual é o papel do LLM em um agente de IA?"),
    ])
    def test_different_questions_are_kept(self, first, second):
        merged = op._merge_unique([Flashcard(first, "x")], [Flashcard(second, "y")])
        assert len(merged) == 2


class TestDedupeBullets:
    def test_drops_repeated_and_rephrased_bullets_and_blank_lines(self):
        summary = (
            "- A IA indexa o conhecimento do Obsidian.\n\n"
            "- O fluxo de estudos é do próprio indivíduo.\n\n"
            "- A IA indexa o conhecimento do Obsidian.\n"
            "- A IA pode indexar o conhecimento armazenado no Obsidian.\n"
            "- A fotossíntese ocorre nos cloroplastos.\n"
        )
        assert op._dedupe_bullets(summary) == (
            "- A IA indexa o conhecimento do Obsidian.\n"
            "- O fluxo de estudos é do próprio indivíduo.\n"
            "- A fotossíntese ocorre nos cloroplastos."
        )

    def test_summary_output_is_deduplicated(self):
        with patch.object(op, "_call_ollama", return_value="- Igual.\n\n- Igual.\n- Outro."):
            assert op.summarize(PT_TEXT) == "- Igual.\n- Outro."
