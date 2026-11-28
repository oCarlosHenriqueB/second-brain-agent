"""
tests/test_ingestion.py

Tests for ingestion/: the PDF loader, page selection, and extension routing.
PDFs are generated on the fly in tmp_path (see tests/pdf_factory.py).
"""

from __future__ import annotations

import pytest

from ingestion import load
from ingestion import pdf
from tests.pdf_factory import make_pdf


@pytest.fixture
def three_pages(tmp_path):
    return make_pdf(tmp_path / "apostila.pdf", [
        ["Página um: fotossíntese."],
        ["Página dois: respiração."],
        ["Página três: ciclo de Calvin."],
    ])


# ── PDF loader ─────────────────────────────────────────────────────────────────

class TestPdfLoad:
    def test_reads_all_pages_in_order(self, three_pages):
        text = pdf.load(three_pages)
        assert text.index("um") < text.index("dois") < text.index("três")

    def test_keeps_accents(self, three_pages):
        assert "fotossíntese" in pdf.load(three_pages)

    def test_page_selection(self, three_pages):
        text = pdf.load(three_pages, pages="2-3")
        assert "Página um" not in text
        assert "Página dois" in text and "Página três" in text

    def test_joins_hyphenated_words_and_drops_page_numbers(self, tmp_path):
        path = make_pdf(tmp_path / "a.pdf", [["A fotos-", "síntese produz oxigênio.", "12"]])
        text = pdf.load(path)
        assert "fotossíntese" in text
        assert "12" not in text

    def test_skips_pages_without_text(self, tmp_path):
        path = make_pdf(tmp_path / "a.pdf", [["Com texto."], None])
        assert pdf.load(path) == "Com texto."

    def test_scanned_pdf_raises_helpful_error(self, tmp_path):
        path = make_pdf(tmp_path / "scan.pdf", [None, None])
        with pytest.raises(ValueError, match="scanned"):
            pdf.load(path)

    def test_missing_file(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            pdf.load(tmp_path / "nope.pdf")

    def test_not_a_pdf(self, tmp_path):
        path = tmp_path / "fake.pdf"
        path.write_text("isto não é um PDF")
        with pytest.raises(ValueError, match="Could not read PDF"):
            pdf.load(path)


class TestParsePages:
    @pytest.mark.parametrize("spec, expected", [
        ("1", [0]),
        ("1-3", [0, 1, 2]),
        ("1-2,5", [0, 1, 4]),
        (" 3 , 1-2 ", [0, 1, 2]),
        ("2,2,1-2", [0, 1]),
    ])
    def test_valid(self, spec, expected):
        assert pdf.parse_pages(spec, total=5) == expected

    @pytest.mark.parametrize("spec", ["0", "6", "3-2", "1-9", "a", "1-", ",", "1;2"])
    def test_invalid(self, spec):
        with pytest.raises(ValueError):
            pdf.parse_pages(spec, total=5)


# ── Routing by extension ───────────────────────────────────────────────────────

class TestLoadRouting:
    def test_pdf_goes_to_pdf_loader(self, three_pages):
        assert "Página dois" in load(three_pages)

    def test_uppercase_extension(self, tmp_path):
        path = make_pdf(tmp_path / "AULA.PDF", [["Aula em maiúsculas."]])
        assert load(path) == "Aula em maiúsculas."

    def test_pages_forwarded_to_pdf(self, three_pages):
        assert load(three_pages, pages="1") == "Página um: fotossíntese."

    @pytest.mark.parametrize("name", ["notas.txt", "notas.md"])
    def test_text_files_go_to_text_loader(self, tmp_path, name):
        path = tmp_path / name
        path.write_text("Conteúdo em texto.", encoding="utf-8")
        assert load(path) == "Conteúdo em texto."

    def test_pages_with_text_file_is_an_error(self, tmp_path):
        path = tmp_path / "notas.txt"
        path.write_text("x", encoding="utf-8")
        with pytest.raises(ValueError, match="only works with PDF"):
            load(path, pages="1")
