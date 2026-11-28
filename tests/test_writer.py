"""
tests/test_writer.py

Unit tests for core/writer.py (FileWriter and ObsidianWriter).
Uses pytest's tmp_path — nothing is written outside a temporary directory.
"""

from __future__ import annotations

from datetime import datetime

import pytest

from core.models import Flashcard, FlashcardDeck, ProcessResult, Summary
from core.writer import (
    USER_PLACEHOLDER,
    USER_SECTION,
    BaseWriter,
    FileWriter,
    ObsidianWriter,
    ensure_review_base,
    write_index,
)


# ── Helpers ────────────────────────────────────────────────────────────────────

def make_result(topic: str = "RAG", source: str = "artigo.txt", day: int = 28) -> ProcessResult:
    cards = [Flashcard("What is RAG?", "Retrieval + generation.")]
    return ProcessResult(
        topic=topic,
        source=source,
        summary=Summary(text="RAG combines retrieval with generation.", word_count=5),
        flashcards=FlashcardDeck(cards=cards, markdown=cards[0].to_markdown()),
        created_at=datetime(2026, 11, day, 10, 0),
    )


def parse_frontmatter(content: str) -> dict[str, str]:
    """Minimal frontmatter parser: returns raw 'key: value' pairs."""
    assert content.startswith("---\n")
    block = content.split("---\n")[1]
    return dict(line.split(": ", 1) for line in block.strip().splitlines())


def write(vault, topic="RAG", source_file=None, **kw):
    writer = ObsidianWriter(vault_path=vault, topic=topic, source_file=source_file)
    writer.write(make_result(topic=topic, **kw))
    return writer


WIKI = ("IA", "wiki")


# ── ObsidianWriter: layout ─────────────────────────────────────────────────────

class TestLayout:
    def test_is_a_base_writer(self, tmp_path):
        assert isinstance(ObsidianWriter(vault_path=tmp_path, topic="RAG"), BaseWriter)

    def test_notes_go_to_ia_wiki_topic_folder(self, tmp_path):
        writer = write(tmp_path)
        folder = tmp_path.joinpath(*WIKI, "RAG")
        assert writer.summary_path == folder / "RAG — Resumo.md"
        assert writer.flashcards_path == folder / "RAG — Flashcards.md"
        assert writer.summary_path.is_file() and writer.flashcards_path.is_file()

    def test_nothing_written_outside_ia_folder(self, tmp_path):
        (tmp_path / "Minha nota.md").write_text("minha", encoding="utf-8")
        write(tmp_path)
        top_level = sorted(p.name for p in tmp_path.iterdir())
        assert top_level == ["IA", "Minha nota.md"]
        assert (tmp_path / "Minha nota.md").read_text(encoding="utf-8") == "minha"

    def test_custom_ai_folder(self, tmp_path):
        writer = ObsidianWriter(vault_path=tmp_path, topic="RAG", ai_folder="Agente")
        writer.write(make_result())
        assert writer.summary_path == tmp_path / "Agente" / "wiki" / "RAG" / "RAG — Resumo.md"

    def test_accepts_string_vault_path(self, tmp_path):
        writer = ObsidianWriter(vault_path=str(tmp_path), topic="RAG")
        writer.write(make_result())
        assert writer.summary_path.is_file()

    def test_note_names_are_distinct_per_topic(self, tmp_path):
        for topic in ("RAG", "Agentes"):
            write(tmp_path, topic=topic)
        names = sorted(p.name for p in tmp_path.joinpath(*WIKI).rglob("* — *.md"))
        assert names == ["Agentes — Flashcards.md", "Agentes — Resumo.md",
                         "RAG — Flashcards.md", "RAG — Resumo.md"]

    @pytest.mark.parametrize(
        "topic, folder",
        [
            ("IA/ML", "IA-ML"),
            ("../fora", "-fora"),
            ("C++: básico?", "C++ - básico-"),
            ("Agentes de IA: o ciclo", "Agentes de IA - o ciclo"),
            ("   ", "Unknown"),
            ("..", "Unknown"),
        ],
    )
    def test_topic_becomes_single_safe_folder(self, tmp_path, topic, folder):
        writer = write(tmp_path, topic=topic)
        wiki = tmp_path.joinpath(*WIKI)
        assert writer.note_dir == wiki / folder
        assert writer.summary_path == wiki / folder / f"{folder} — Resumo.md"
        assert writer.summary_path.is_file()


# ── ObsidianWriter: note content ───────────────────────────────────────────────

class TestNotes:
    def test_summary_frontmatter_marks_ai_and_review(self, tmp_path):
        content = write(tmp_path).summary_path.read_text(encoding="utf-8")
        meta = parse_frontmatter(content)
        assert meta["title"] == '"RAG — Resumo"'
        assert meta["tema"] == '"RAG"'
        assert meta["date"] == "2026-11-28"
        assert meta["tags"] == '["second-brain", "summary"]'
        assert meta["autor"] == "ia"
        assert meta["status"] == "a-revisar"
        assert meta["source"] == '"artigo.txt"'

    def test_summary_body_has_user_section_and_link(self, tmp_path):
        content = write(tmp_path).summary_path.read_text(encoding="utf-8")
        assert "RAG combines retrieval with generation." in content
        assert f"{USER_SECTION}\n\n{USER_PLACEHOLDER}" in content
        assert content.rstrip().endswith("Flashcards: [[RAG — Flashcards]]")

    def test_flashcards_note(self, tmp_path):
        content = write(tmp_path).flashcards_path.read_text(encoding="utf-8")
        meta = parse_frontmatter(content)
        assert meta["title"] == '"RAG — Flashcards"'
        assert meta["status"] == "a-revisar"
        assert "**Q:** What is RAG?" in content
        assert USER_SECTION not in content
        assert content.rstrip().endswith("Resumo: [[RAG — Resumo]]")

    def test_quotes_in_topic_and_source_are_escaped(self, tmp_path):
        writer = write(tmp_path, topic='O "melhor" RAG', source='notas "v2".txt')
        meta = parse_frontmatter(writer.summary_path.read_text(encoding="utf-8"))
        assert meta["title"] == '"O \\"melhor\\" RAG — Resumo"'
        assert meta["source"] == '"notas \\"v2\\".txt"'

    def test_keeps_accents_readable(self, tmp_path):
        writer = write(tmp_path, topic="Introdução à IA")
        assert '"Introdução à IA — Resumo"' in writer.summary_path.read_text(encoding="utf-8")


# ── ObsidianWriter: the user's own section ─────────────────────────────────────

class TestUserSection:
    def test_user_text_survives_reprocessing(self, tmp_path):
        writer = write(tmp_path)
        content = writer.summary_path.read_text(encoding="utf-8")
        mine = "RAG busca antes de gerar.\n\n- Lembrar: reduz alucinação."
        writer.summary_path.write_text(content.replace(USER_PLACEHOLDER, mine), encoding="utf-8")

        write(tmp_path, source="outro.txt")

        again = writer.summary_path.read_text(encoding="utf-8")
        assert mine in again
        assert USER_PLACEHOLDER not in again
        assert '"outro.txt"' in again  # the AI part was refreshed

    def test_reprocessing_resets_status_to_review(self, tmp_path):
        writer = write(tmp_path)
        content = writer.summary_path.read_text(encoding="utf-8")
        writer.summary_path.write_text(content.replace("status: a-revisar", "status: revisado"),
                                       encoding="utf-8")
        write(tmp_path)
        assert "status: a-revisar" in writer.summary_path.read_text(encoding="utf-8")

    def test_placeholder_is_not_treated_as_user_text(self, tmp_path):
        write(tmp_path)
        writer = write(tmp_path)
        content = writer.summary_path.read_text(encoding="utf-8")
        assert content.count(USER_PLACEHOLDER) == 1


# ── ObsidianWriter: raw/ ───────────────────────────────────────────────────────

class TestRaw:
    @pytest.fixture
    def source(self, tmp_path):
        path = tmp_path / "in" / "aula.pdf"
        path.parent.mkdir()
        path.write_bytes(b"%PDF fake")
        return path

    def test_original_is_copied_and_linked(self, tmp_path, source):
        vault = tmp_path / "vault"
        writer = write(vault, source_file=source)

        raw = vault / "IA" / "raw" / "aula.pdf"
        assert writer.raw_path == raw
        assert raw.read_bytes() == b"%PDF fake"
        assert source.exists()  # copied, not moved
        content = writer.summary_path.read_text(encoding="utf-8")
        assert parse_frontmatter(content)["original"] == '"[[IA/raw/aula.pdf]]"'
        assert "Original: [[IA/raw/aula.pdf]]" in content

    def test_same_file_is_stored_once(self, tmp_path, source):
        vault = tmp_path / "vault"
        write(vault, source_file=source)
        write(vault, source_file=source)
        assert [p.name for p in (vault / "IA" / "raw").iterdir()] == ["aula.pdf"]

    def test_different_file_with_same_name_gets_suffix(self, tmp_path, source):
        vault = tmp_path / "vault"
        write(vault, source_file=source)
        source.write_bytes(b"%PDF other")
        writer = write(vault, topic="Outro", source_file=source)
        assert writer.raw_path == vault / "IA" / "raw" / "aula-2.pdf"

    def test_file_already_in_raw_is_not_copied(self, tmp_path):
        vault = tmp_path / "vault"
        inbox = vault / "IA" / "raw" / "artigo.txt"
        inbox.parent.mkdir(parents=True)
        inbox.write_text("texto", encoding="utf-8")
        writer = write(vault, source_file=inbox)
        assert writer.raw_path == inbox.resolve()
        assert [p.name for p in inbox.parent.iterdir()] == ["artigo.txt"]

    def test_no_source_file_means_no_raw(self, tmp_path):
        writer = write(tmp_path)
        assert writer.raw_path is None
        assert not (tmp_path / "IA" / "raw").exists()
        assert "original:" not in writer.summary_path.read_text(encoding="utf-8")


# ── Índice and Fila de revisão ─────────────────────────────────────────────────

class TestIndex:
    def test_index_lists_topics_newest_first(self, tmp_path):
        write(tmp_path, topic="Antigo", day=1)
        write(tmp_path, topic="Beta", day=28)
        write(tmp_path, topic="Alfa", day=28)

        index = (tmp_path / "IA" / "wiki" / "Índice.md").read_text(encoding="utf-8")
        topics = [line for line in index.splitlines() if line.startswith("- ")]
        assert topics[0].startswith("- [[Alfa — Resumo|Alfa]] · [[Alfa — Flashcards|flashcards]]")
        assert topics[1].startswith("- [[Beta — Resumo|Beta]]")
        assert topics[2].startswith("- [[Antigo — Resumo|Antigo]]")
        assert "2026-11-01 · ⏳ a revisar · fonte: artigo.txt" in topics[2]

    def test_index_counts_pending_and_shows_revisado(self, tmp_path):
        writer = write(tmp_path, topic="Feito")
        write(tmp_path, topic="Pendente")
        content = writer.summary_path.read_text(encoding="utf-8")
        writer.summary_path.write_text(content.replace("a-revisar", "revisado"), encoding="utf-8")

        index_path = write_index(tmp_path / "IA" / "wiki")
        index = index_path.read_text(encoding="utf-8")
        assert "**1 de 2** temas a revisar" in index
        assert "[[Feito — Resumo|Feito]]" in index and "✅ revisado" in index

    def test_index_links_to_review_queue(self, tmp_path):
        write(tmp_path)
        index = (tmp_path / "IA" / "wiki" / "Índice.md").read_text(encoding="utf-8")
        assert "[[Fila de revisão.base|Abrir a fila de revisão]]" in index

    def test_empty_wiki(self, tmp_path):
        index = write_index(tmp_path / "wiki").read_text(encoding="utf-8")
        assert "Nenhum tema processado ainda" in index


class TestReviewBase:
    def test_created_with_folder_filter(self, tmp_path):
        writer = write(tmp_path)
        base = writer.review_base_path.read_text(encoding="utf-8")
        assert writer.review_base_path == tmp_path / "IA" / "Fila de revisão.base"
        assert 'file.inFolder("IA/wiki")' in base
        assert 'note.status == "a-revisar"' in base
        assert "name: A revisar" in base and "name: Todos os temas" in base

    def test_never_overwritten(self, tmp_path):
        path = tmp_path / "Fila de revisão.base"
        path.write_text("minha versão", encoding="utf-8")
        assert ensure_review_base(path, tmp_path) is False
        assert path.read_text(encoding="utf-8") == "minha versão"


# ── FileWriter ─────────────────────────────────────────────────────────────────

class TestFileWriter:
    def test_writes_both_files(self, tmp_path):
        FileWriter(output_dir=tmp_path / "out").write(make_result())

        assert (tmp_path / "out" / "summary.md").is_file()
        assert (tmp_path / "out" / "flashcards.md").is_file()
