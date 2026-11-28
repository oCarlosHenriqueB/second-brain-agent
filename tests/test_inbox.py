"""
tests/test_inbox.py

The inbox: files dropped into {vault}/IA/raw/ are found, named and processed.
Mock provider only; everything lives in tmp_path.
"""

from __future__ import annotations

import os
import time

import pytest
from typer.testing import CliRunner

from cli import main as cli
from core.writer import ObsidianWriter, find_unprocessed
from ingestion.text import load as load_text
from tests.pdf_factory import make_pdf
from tests.test_writer import make_result

ENV_KEYS = ("LLM_PROVIDER", "OBSIDIAN_VAULT_PATH", "OBSIDIAN_AI_FOLDER")


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for key in ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    yield
    for key in ENV_KEYS:
        os.environ.pop(key, None)


@pytest.fixture
def vault(tmp_path):
    raw = tmp_path / "IA" / "raw"
    raw.mkdir(parents=True)
    return tmp_path


def drop(vault, name, content="Um texto sobre fotossíntese e luz."):
    path = vault / "IA" / "raw" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


# ── find_unprocessed ───────────────────────────────────────────────────────────

class TestFindUnprocessed:
    def test_new_files_are_pending(self, vault):
        drop(vault, "a.txt")
        drop(vault, "b.md")
        assert [p.name for p in find_unprocessed(vault)] == ["a.txt", "b.md"]

    def test_processed_file_is_not_pending(self, vault):
        done = drop(vault, "feito.txt")
        drop(vault, "novo.txt")
        ObsidianWriter(vault_path=vault, topic="Feito", source_file=done).write(make_result())
        assert [p.name for p in find_unprocessed(vault)] == ["novo.txt"]

    def test_skips_hidden_and_unsupported(self, vault):
        drop(vault, ".DS_Store")
        drop(vault, "foto.png")
        drop(vault, "ok.txt")
        assert [p.name for p in find_unprocessed(vault)] == ["ok.txt"]

    def test_includes_subfolders_and_pdfs(self, vault):
        (vault / "IA" / "raw" / "aulas").mkdir()
        make_pdf(vault / "IA" / "raw" / "aulas" / "aula1.pdf", [["Texto."]])
        assert [p.name for p in find_unprocessed(vault)] == ["aula1.pdf"]

    def test_oldest_first(self, vault):
        new = drop(vault, "a-novo.txt")
        old = drop(vault, "z-antigo.txt")
        past = time.time() - 3600
        os.utime(old, (past, past))
        assert [p.name for p in find_unprocessed(vault)] == [old.name, new.name]

    def test_no_raw_folder(self, tmp_path):
        assert find_unprocessed(tmp_path) == []

    def test_custom_ai_folder(self, tmp_path):
        (tmp_path / "Agente" / "raw").mkdir(parents=True)
        (tmp_path / "Agente" / "raw" / "x.txt").write_text("x", encoding="utf-8")
        assert [p.name for p in find_unprocessed(tmp_path, "Agente")] == ["x.txt"]


# ── Topic and Markdown ─────────────────────────────────────────────────────────

class TestGuessTopic:
    @pytest.mark.parametrize("name, topic", [
        ("revolucao-industrial.txt", "Revolucao industrial"),
        ("aula_03_biologia.pdf", "Aula 03 biologia"),
        ("RAG.md", "RAG"),
    ])
    def test_from_file_name(self, tmp_path, name, topic):
        path = tmp_path / name
        path.write_text("x", encoding="utf-8")
        assert cli.guess_topic(path) == topic

    def test_from_web_clipper_title(self, tmp_path):
        path = tmp_path / "clip.md"
        path.write_text('---\ntitle: "O que é RAG?"\nsource: "https://x"\n---\nTexto.', encoding="utf-8")
        assert cli.guess_topic(path) == "O que é RAG?"


class TestMarkdownFrontmatter:
    def test_frontmatter_is_not_sent_to_the_model(self, tmp_path):
        path = tmp_path / "clip.md"
        path.write_text('---\ntitle: "RAG"\nsource: "https://x"\n---\n\n# RAG\nConteúdo.', encoding="utf-8")
        assert load_text(path) == "# RAG\nConteúdo."

    def test_txt_keeps_leading_dashes(self, tmp_path):
        path = tmp_path / "a.txt"
        path.write_text("---\nnão é frontmatter\n---\nresto", encoding="utf-8")
        assert load_text(path).startswith("---")

    def test_frontmatter_only_is_empty(self, tmp_path):
        path = tmp_path / "vazio.md"
        path.write_text("---\ntitle: x\n---\n", encoding="utf-8")
        with pytest.raises(ValueError, match="empty"):
            load_text(path)


# ── CLI --inbox ────────────────────────────────────────────────────────────────

def run_cli(vault, monkeypatch, *args):
    env = vault / ".env-test"
    env.write_text(f"LLM_PROVIDER=mock\nOBSIDIAN_VAULT_PATH={vault}\n", encoding="utf-8")
    monkeypatch.setattr(cli, "ENV_FILE", env)
    return CliRunner().invoke(cli.app, list(args))


class TestInboxCli:
    def test_processes_every_new_file(self, vault, monkeypatch):
        drop(vault, "revolucao-industrial.txt")
        drop(vault, "clip.md", '---\ntitle: "Artigo RAG"\n---\nRAG busca e gera.')

        result = run_cli(vault, monkeypatch, "--inbox")

        assert result.exit_code == 0, result.output
        assert "2 new file(s)" in result.output
        assert "Inbox done. 2 processed" in result.output
        wiki = vault / "IA" / "wiki"
        assert (wiki / "Revolucao industrial" / "Revolucao industrial — Resumo.md").is_file()
        assert (wiki / "Artigo RAG" / "Artigo RAG — Resumo.md").is_file()
        assert find_unprocessed(vault) == []

    def test_second_run_finds_nothing(self, vault, monkeypatch):
        drop(vault, "a.txt")
        run_cli(vault, monkeypatch, "--inbox")
        result = run_cli(vault, monkeypatch, "--inbox")
        assert "Inbox empty" in result.output

    def test_one_bad_file_does_not_stop_the_rest(self, vault, monkeypatch):
        make_pdf(vault / "IA" / "raw" / "escaneado.pdf", [None])  # no text layer
        drop(vault, "bom.txt")

        result = run_cli(vault, monkeypatch, "--inbox")

        assert result.exit_code == 0, result.output
        assert "1 processed" in result.output
        assert "1 failed:" in result.output and "escaneado.pdf" in result.output
        assert [p.name for p in find_unprocessed(vault)] == ["escaneado.pdf"]  # retried next time

    def test_inbox_does_not_copy_raw_files_again(self, vault, monkeypatch):
        drop(vault, "a.txt")
        run_cli(vault, monkeypatch, "--inbox")
        assert sorted(p.name for p in (vault / "IA" / "raw").iterdir()) == ["a.txt"]

    def test_needs_a_vault(self, tmp_path, monkeypatch):
        env = tmp_path / ".env-test"
        env.write_text("LLM_PROVIDER=mock\n", encoding="utf-8")
        monkeypatch.setattr(cli, "ENV_FILE", env)
        result = CliRunner().invoke(cli.app, ["--inbox"])
        assert result.exit_code == 1
        assert "OBSIDIAN_VAULT_PATH" in result.output

    def test_cannot_combine_with_file(self, vault, monkeypatch):
        path = drop(vault, "a.txt")
        result = run_cli(vault, monkeypatch, "--inbox", "--file", str(path))
        assert result.exit_code == 1
        assert "don't combine" in result.output

    def test_file_or_inbox_is_required(self, vault, monkeypatch):
        result = run_cli(vault, monkeypatch)
        assert result.exit_code == 1
        assert "--inbox" in result.output

    def test_single_file_topic_defaults_to_file_name(self, vault, monkeypatch):
        source = vault / "fora" / "ciclo-de-krebs.txt"
        source.parent.mkdir()
        source.write_text("Texto sobre o ciclo.", encoding="utf-8")
        result = run_cli(vault, monkeypatch, "--file", str(source))
        assert result.exit_code == 0, result.output
        assert (vault / "IA" / "wiki" / "Ciclo de krebs" / "Ciclo de krebs — Resumo.md").is_file()
