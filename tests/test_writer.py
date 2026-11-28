"""
tests/test_writer.py

Unit tests for core/writer.py (FileWriter and ObsidianWriter).
Uses pytest's tmp_path — nothing is written outside a temporary directory.
"""

from __future__ import annotations

from datetime import datetime

import pytest

from core.models import Flashcard, FlashcardDeck, ProcessResult, Summary
from core.writer import BaseWriter, FileWriter, ObsidianWriter


# ── Helpers ────────────────────────────────────────────────────────────────────

def make_result(topic: str = "RAG", source: str = "artigo.txt") -> ProcessResult:
    cards = [Flashcard("What is RAG?", "Retrieval + generation.")]
    return ProcessResult(
        topic=topic,
        source=source,
        summary=Summary(text="RAG combines retrieval with generation.", word_count=5),
        flashcards=FlashcardDeck(cards=cards, markdown=cards[0].to_markdown()),
        created_at=datetime(2026, 11, 28, 10, 0),
    )


def parse_frontmatter(content: str) -> dict[str, str]:
    """Minimal frontmatter parser: returns raw 'key: value' pairs."""
    assert content.startswith("---\n")
    block = content.split("---\n")[1]
    return dict(line.split(": ", 1) for line in block.strip().splitlines())


# ── ObsidianWriter ─────────────────────────────────────────────────────────────

class TestObsidianWriter:
    def test_is_a_base_writer(self, tmp_path):
        assert isinstance(ObsidianWriter(vault_path=tmp_path, topic="RAG"), BaseWriter)

    def test_creates_topic_folder_with_both_files(self, tmp_path):
        ObsidianWriter(vault_path=tmp_path, topic="RAG").write(make_result())

        assert (tmp_path / "RAG" / "RAG — Resumo.md").is_file()
        assert (tmp_path / "RAG" / "RAG — Flashcards.md").is_file()

    def test_accepts_string_vault_path(self, tmp_path):
        ObsidianWriter(vault_path=str(tmp_path), topic="RAG").write(make_result())
        assert (tmp_path / "RAG" / "RAG — Resumo.md").is_file()

    def test_overwrites_existing_notes(self, tmp_path):
        writer = ObsidianWriter(vault_path=tmp_path, topic="RAG")
        writer.write(make_result())
        writer.write(make_result(source="outro.txt"))

        content = (tmp_path / "RAG" / "RAG — Resumo.md").read_text(encoding="utf-8")
        assert '"outro.txt"' in content

    def test_summary_frontmatter_and_body(self, tmp_path):
        ObsidianWriter(vault_path=tmp_path, topic="RAG").write(make_result())
        content = (tmp_path / "RAG" / "RAG — Resumo.md").read_text(encoding="utf-8")

        meta = parse_frontmatter(content)
        assert meta["title"] == '"RAG — Resumo"'
        assert meta["date"] == "2026-11-28"
        assert meta["tags"] == '["second-brain", "summary"]'
        assert meta["source"] == '"artigo.txt"'
        assert "RAG combines retrieval with generation." in content
        assert content.rstrip().endswith("Flashcards: [[RAG — Flashcards]]")

    def test_flashcards_frontmatter_and_body(self, tmp_path):
        ObsidianWriter(vault_path=tmp_path, topic="RAG").write(make_result())
        content = (tmp_path / "RAG" / "RAG — Flashcards.md").read_text(encoding="utf-8")

        meta = parse_frontmatter(content)
        assert meta["title"] == '"RAG — Flashcards"'
        assert meta["tags"] == '["second-brain", "flashcards"]'
        assert "**Q:** What is RAG?" in content
        assert content.rstrip().endswith("Resumo: [[RAG — Resumo]]")

    def test_quotes_in_topic_and_source_are_escaped(self, tmp_path):
        result = make_result(topic='O "melhor" RAG', source='notas "v2".txt')
        ObsidianWriter(vault_path=tmp_path, topic=result.topic).write(result)

        note = next(tmp_path.glob("*/* — Resumo.md"))
        meta = parse_frontmatter(note.read_text(encoding="utf-8"))
        assert meta["title"] == '"O \\"melhor\\" RAG — Resumo"'
        assert meta["source"] == '"notas \\"v2\\".txt"'

    def test_keeps_accents_readable(self, tmp_path):
        result = make_result(topic="Introdução à IA")
        ObsidianWriter(vault_path=tmp_path, topic=result.topic).write(result)

        content = (tmp_path / "Introdução à IA" / "Introdução à IA — Resumo.md").read_text(encoding="utf-8")
        assert '"Introdução à IA — Resumo"' in content

    @pytest.mark.parametrize(
        "topic, folder",
        [
            ("IA/ML", "IA-ML"),
            ("../fora", "-fora"),
            ("C++: básico?", "C++- básico-"),
            ("   ", "Unknown"),
            ("..", "Unknown"),
        ],
    )
    def test_topic_becomes_single_safe_folder(self, tmp_path, topic, folder):
        writer = ObsidianWriter(vault_path=tmp_path, topic=topic)
        writer.write(make_result(topic=topic))

        assert writer.note_dir == tmp_path / folder
        assert writer.note_dir.parent == tmp_path
        assert writer.summary_path == tmp_path / folder / f"{folder} — Resumo.md"
        assert writer.summary_path.is_file()


# ── FileWriter ─────────────────────────────────────────────────────────────────

    def test_note_names_are_distinct_per_topic(self, tmp_path):
        for topic in ("RAG", "Agentes"):
            ObsidianWriter(vault_path=tmp_path, topic=topic).write(make_result(topic=topic))
        names = sorted(p.name for p in tmp_path.rglob("*.md"))
        assert names == ["Agentes — Flashcards.md", "Agentes — Resumo.md", "RAG — Flashcards.md", "RAG — Resumo.md"]


class TestFileWriter:
    def test_writes_both_files(self, tmp_path):
        FileWriter(output_dir=tmp_path / "out").write(make_result())

        assert (tmp_path / "out" / "summary.md").is_file()
        assert (tmp_path / "out" / "flashcards.md").is_file()
