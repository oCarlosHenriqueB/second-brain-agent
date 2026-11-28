"""
tests/test_cli.py

Tests for cli/main.py: .env loading and end-to-end runs with the mock provider.
All files live in pytest's tmp_path; the real project .env is never read.
"""

from __future__ import annotations

import os

import pytest
from typer.testing import CliRunner

from cli import main as cli

ENV_KEYS = ("LLM_PROVIDER", "OLLAMA_MODEL", "OBSIDIAN_VAULT_PATH")


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    """Start without these variables and remove whatever load_env() set."""
    for key in ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    yield
    for key in ENV_KEYS:
        os.environ.pop(key, None)


# ── load_env ───────────────────────────────────────────────────────────────────

class TestLoadEnv:
    def test_loads_values_from_file(self, tmp_path, monkeypatch):
        env = tmp_path / ".env"
        env.write_text("LLM_PROVIDER=mock\nOLLAMA_MODEL=llama3.2:3b\n")

        assert cli.load_env(env) is True
        assert os.environ["LLM_PROVIDER"] == "mock"
        assert os.environ["OLLAMA_MODEL"] == "llama3.2:3b"

    def test_shell_variables_win_over_file(self, tmp_path, monkeypatch):
        env = tmp_path / ".env"
        env.write_text("LLM_PROVIDER=ollama\n")
        monkeypatch.setenv("LLM_PROVIDER", "mock")

        cli.load_env(env)
        assert os.environ["LLM_PROVIDER"] == "mock"

    def test_missing_file_is_fine(self, tmp_path):
        assert cli.load_env(tmp_path / "nope.env") is False

    def test_default_path_is_project_root(self):
        assert cli.ENV_FILE.name == ".env"
        assert (cli.ENV_FILE.parent / "cli" / "main.py").is_file()


# ── End to end ─────────────────────────────────────────────────────────────────

class TestCliRun:
    def test_env_file_selects_provider_and_vault(self, tmp_path, monkeypatch):
        vault = tmp_path / "vault"
        env = tmp_path / ".env"
        env.write_text(f"LLM_PROVIDER=mock\nOBSIDIAN_VAULT_PATH={vault}\n")
        monkeypatch.setattr(cli, "ENV_FILE", env)

        source = tmp_path / "in.txt"
        source.write_text("Um texto curto sobre agentes de IA e memória.")

        result = CliRunner().invoke(cli.app, ["--file", str(source), "--topic", "IA"])

        assert result.exit_code == 0, result.output
        assert "Provider: mock" in result.output
        wiki = vault / "IA" / "wiki"
        assert (wiki / "IA" / "IA — Resumo.md").is_file()
        assert (wiki / "IA" / "IA — Flashcards.md").is_file()
        assert (vault / "IA" / "raw" / "in.txt").is_file()
        assert (wiki / "Índice.md").is_file()
        assert (vault / "IA" / "Fila de revisão.base").is_file()
        assert "Original kept" in result.output

    def test_pdf_with_pages(self, tmp_path, monkeypatch):
        from tests.pdf_factory import make_pdf

        env = tmp_path / ".env"
        env.write_text("LLM_PROVIDER=mock\n")
        monkeypatch.setattr(cli, "ENV_FILE", env)
        source = make_pdf(tmp_path / "apostila.pdf", [["Capa."], ["Fotossíntese e luz."], ["Fim."]])
        out = tmp_path / "out"

        result = CliRunner().invoke(
            cli.app, ["--file", str(source), "--topic", "Bio", "--pages", "2", "-o", str(out)]
        )

        assert result.exit_code == 0, result.output
        assert "(pages 2)" in result.output
        assert "apostila.pdf (pages 2)" in (out / "summary.md").read_text(encoding="utf-8")

    def test_bad_page_selection_is_a_clean_error(self, tmp_path, monkeypatch):
        from tests.pdf_factory import make_pdf

        monkeypatch.setattr(cli, "ENV_FILE", tmp_path / "none.env")
        source = make_pdf(tmp_path / "a.pdf", [["Uma página."]])

        result = CliRunner().invoke(cli.app, ["--file", str(source), "--pages", "5"])

        assert result.exit_code == 1
        assert "out of range" in result.output
