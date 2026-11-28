"""
core/writer.py

Output adapters for persisting ProcessResult.

Rules (ARCHITECTURE.md):
- BaseWriter defines the contract — pipeline depends only on this abstraction.
- Concrete writers (FileWriter, ObsidianWriter, etc.) implement the contract.
- pipeline.py never imports a concrete writer directly.

Writers:
    FileWriter      → outputs/summary.md + outputs/flashcards.md
    ObsidianWriter  → {vault}/IA/wiki/{topic}/{topic} — Resumo.md + … — Flashcards.md,
                      original copied to {vault}/IA/raw/, plus IA/wiki/Índice.md and
                      IA/Fila de revisão.base
"""

from __future__ import annotations

import json
import re
import shutil
from abc import ABC, abstractmethod
from pathlib import Path

from core.models import ProcessResult

# Characters not allowed in folder names on macOS/Windows or in Obsidian links.
_UNSAFE_PATH_CHARS = re.compile(r'[\\/:*?"<>|#^\[\]]')


def _safe_folder_name(topic: str) -> str:
    """Turn a topic into a single, safe folder name (no nesting, no traversal)."""
    name = re.sub(r"\s*:\s+", " - ", topic)          # "IA: ciclo" → "IA - ciclo"
    name = _UNSAFE_PATH_CHARS.sub("-", name).strip().strip(".").strip()
    return name or "Unknown"


def _yaml_str(value: str) -> str:
    """Quote a string for YAML. JSON strings are valid YAML double-quoted scalars."""
    return json.dumps(value, ensure_ascii=False)


class BaseWriter(ABC):
    """Abstract output adapter. All writers must implement write()."""

    @abstractmethod
    def write(self, result: ProcessResult) -> None:
        """Persist a ProcessResult in whatever medium this writer targets."""


class FileWriter(BaseWriter):
    """
    Writes summary and flashcards as Markdown files to a local directory.

    Output:
        <output_dir>/summary.md
        <output_dir>/flashcards.md
    """

    def __init__(self, output_dir: str | Path = "outputs") -> None:
        self.output_dir = Path(output_dir)
        self.summary_path = self.output_dir / "summary.md"
        self.flashcards_path = self.output_dir / "flashcards.md"

    def write(self, result: ProcessResult) -> None:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self._write_summary(result)
        self._write_flashcards(result)

    def _write_summary(self, result: ProcessResult) -> None:
        content = (
            f"# Summary — {result.topic}\n\n"
            f"> Source: `{result.source}` · Generated: {result.created_at.strftime('%Y-%m-%d %H:%M')}\n\n"
            "---\n\n"
            f"{result.summary.text}\n"
        )
        self.summary_path.write_text(content, encoding="utf-8")

    def _write_flashcards(self, result: ProcessResult) -> None:
        content = (
            f"# Flashcards — {result.topic}\n\n"
            f"> Source: `{result.source}` · Generated: {result.created_at.strftime('%Y-%m-%d %H:%M')}\n\n"
            "---\n\n"
            f"{result.flashcards.markdown}\n"
        )
        self.flashcards_path.write_text(content, encoding="utf-8")


class ObsidianWriter(BaseWriter):
    """
    Writes into a dedicated AI area of an Obsidian vault, kept apart from the
    user's own notes (see ARCHITECTURE.md, "AI area in the vault"):

        {vault}/IA/raw/<original file>                ← source, copied once, never edited
        {vault}/IA/wiki/<Tema>/<Tema> — Resumo.md      ← autor: ia · status: a-revisar
        {vault}/IA/wiki/<Tema>/<Tema> — Flashcards.md
        {vault}/IA/wiki/Índice.md                      ← regenerated on every run
        {vault}/IA/Fila de revisão.base                ← created once, then left to the user

    The summary ends with an "O que eu entendi" section for the user's own words.
    It is preserved when the topic is processed again.
    """

    def __init__(
        self,
        vault_path: str | Path,
        topic: str,
        *,
        source_file: str | Path | None = None,
        ai_folder: str = "IA",
    ) -> None:
        self.vault = Path(vault_path)
        self.ai_dir = self.vault / (_safe_folder_name(ai_folder) if ai_folder else "IA")
        self.raw_dir = self.ai_dir / "raw"
        self.wiki_dir = self.ai_dir / "wiki"
        self.index_path = self.wiki_dir / f"{INDEX_NAME}.md"
        self.review_base_path = self.ai_dir / f"{REVIEW_BASE_NAME}.base"
        self.source_file = Path(source_file) if source_file else None

        name = _safe_folder_name(topic)
        self.note_dir = self.wiki_dir / name
        self.summary_name = f"{name} — Resumo"
        self.flashcards_name = f"{name} — Flashcards"
        self.summary_path = self.note_dir / f"{self.summary_name}.md"
        self.flashcards_path = self.note_dir / f"{self.flashcards_name}.md"
        self.raw_path: Path | None = None

    def write(self, result: ProcessResult) -> None:
        self.note_dir.mkdir(parents=True, exist_ok=True)
        self.raw_path = self._store_raw()
        user_notes = _read_user_section(self.summary_path)
        self._write_summary(result, user_notes)
        self._write_flashcards(result)
        write_index(self.wiki_dir)
        ensure_review_base(self.review_base_path, self.wiki_dir.relative_to(self.vault))

    # ── raw/ ───────────────────────────────────────────────────────────────────

    def _store_raw(self) -> Path | None:
        """Copy the source into raw/ (once). Returns its path inside the vault."""
        if not self.source_file or not self.source_file.is_file():
            return None
        source = self.source_file.resolve()
        if self.raw_dir.resolve() in source.parents:
            return source  # already in raw/ (e.g. dropped there by the user)

        self.raw_dir.mkdir(parents=True, exist_ok=True)
        data = source.read_bytes()
        candidate = self.raw_dir / source.name
        n = 2
        while candidate.exists():
            if candidate.read_bytes() == data:
                return candidate  # same file already stored
            candidate = self.raw_dir / f"{source.stem}-{n}{source.suffix}"
            n += 1
        shutil.copy2(source, candidate)
        return candidate

    def _raw_link(self) -> str | None:
        if not self.raw_path:
            return None
        try:
            return self.raw_path.resolve().relative_to(self.vault.resolve()).as_posix()
        except ValueError:
            return None

    # ── notes ──────────────────────────────────────────────────────────────────

    def _frontmatter(self, title: str, tags: list[str], result: ProcessResult) -> str:
        date = result.created_at.strftime("%Y-%m-%d")
        tag_list = ", ".join(_yaml_str(t) for t in tags)
        lines = [
            "---",
            f"title: {_yaml_str(title)}",
            f"tema: {_yaml_str(result.topic)}",
            f"date: {date}",
            f"tags: [{tag_list}]",
            "autor: ia",
            f"status: {STATUS_TO_REVIEW}",
            f"source: {_yaml_str(result.source)}",
        ]
        raw = self._raw_link()
        if raw:
            lines.append(f"original: {_yaml_str(f'[[{raw}]]')}")
        return "\n".join(lines) + "\n---\n\n"

    def _footer(self, other_label: str, other_name: str) -> str:
        lines = ["", "", "---", f"{other_label}: [[{other_name}]]"]
        raw = self._raw_link()
        if raw:
            lines.append(f"Original: [[{raw}]]")
        return "\n".join(lines) + "\n"

    def _write_summary(self, result: ProcessResult, user_notes: str | None) -> None:
        frontmatter = self._frontmatter(
            title=f"{result.topic} — Resumo",
            tags=["second-brain", "summary"],
            result=result,
        )
        section = f"\n\n{USER_SECTION}\n\n{user_notes or USER_PLACEHOLDER}"
        content = (
            frontmatter
            + result.summary.text.strip()
            + section
            + self._footer("Flashcards", self.flashcards_name)
        )
        self.summary_path.write_text(content, encoding="utf-8")

    def _write_flashcards(self, result: ProcessResult) -> None:
        frontmatter = self._frontmatter(
            title=f"{result.topic} — Flashcards",
            tags=["second-brain", "flashcards"],
            result=result,
        )
        content = (
            frontmatter
            + result.flashcards.markdown.strip()
            + self._footer("Resumo", self.summary_name)
        )
        self.flashcards_path.write_text(content, encoding="utf-8")


# ── AI area: shared names and helpers ──────────────────────────────────────────

INDEX_NAME = "Índice"
REVIEW_BASE_NAME = "Fila de revisão"
STATUS_TO_REVIEW = "a-revisar"
USER_SECTION = "## O que eu entendi"
USER_PLACEHOLDER = (
    "> Escreva aqui, com as suas palavras, o que você entendeu.\n"
    "> O agente nunca sobrescreve esta seção."
)
_STATUS_LABEL = {"a-revisar": "⏳ a revisar", "revisado": "✅ revisado"}


def _read_user_section(summary_path: Path) -> str | None:
    """Return what the user wrote under USER_SECTION, or None if nothing yet."""
    if not summary_path.exists():
        return None
    text = summary_path.read_text(encoding="utf-8")
    match = re.search(
        re.escape(USER_SECTION) + r"\n(.*?)(?=\n---\nFlashcards: |\Z)", text, re.DOTALL
    )
    if not match:
        return None
    notes = match.group(1).strip()
    if not notes or notes == USER_PLACEHOLDER:
        return None
    return notes


def read_frontmatter(path: Path) -> dict[str, str]:
    """Minimal frontmatter reader: top-level 'key: value' pairs, quotes removed."""
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        return {}
    end = text.find("\n---", 4)
    meta: dict[str, str] = {}
    for line in text[4:end].splitlines():
        key, sep, value = line.partition(":")
        if not sep or line.startswith((" ", "-")):
            continue
        value = value.strip()
        if value.startswith('"'):
            try:
                value = json.loads(value)
            except json.JSONDecodeError:
                value = value.strip('"')
        meta[key.strip()] = value
    return meta


def write_index(wiki_dir: Path) -> Path:
    """
    Rebuild {wiki_dir}/Índice.md: one line per topic, newest first,
    with links to both notes, date, review status and source.
    """
    entries = []
    for summary in sorted(wiki_dir.glob("*/* — Resumo.md")):
        meta = read_frontmatter(summary)
        folder = summary.parent.name
        entries.append({
            "folder": folder,
            "tema": meta.get("tema") or folder,
            "date": meta.get("date", ""),
            "status": meta.get("status", ""),
            "source": meta.get("source", ""),
        })
    entries.sort(key=lambda e: e["tema"].lower())         # A–Z ...
    entries.sort(key=lambda e: e["date"], reverse=True)   # ... within newest-first (stable sort)

    pending = sum(e["status"] == STATUS_TO_REVIEW for e in entries)
    lines = [
        "---",
        f"title: {_yaml_str(INDEX_NAME)}",
        'tags: ["second-brain", "indice"]',
        "autor: ia",
        "---",
        "",
        f"# {INDEX_NAME}",
        "",
        "> Gerado pelo Second Brain Agent e refeito a cada tema processado — não edite aqui.",
        f"> **{pending} de {len(entries)}** temas a revisar · "
        f"[[{REVIEW_BASE_NAME}.base|Abrir a fila de revisão]]",
        "",
    ]
    for e in entries:
        folder = e["folder"]
        status = _STATUS_LABEL.get(e["status"], e["status"])
        parts = [
            f"[[{folder} — Resumo|{e['tema']}]]",
            f"[[{folder} — Flashcards|flashcards]]",
            e["date"],
            status,
        ]
        if e["source"]:
            parts.append(f"fonte: {e['source']}")
        lines.append("- " + " · ".join(p for p in parts if p))
    if not entries:
        lines.append("_Nenhum tema processado ainda._")

    wiki_dir.mkdir(parents=True, exist_ok=True)
    index_path = wiki_dir / f"{INDEX_NAME}.md"
    index_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return index_path


def ensure_review_base(base_path: Path, wiki_folder: Path) -> bool:
    """
    Create the review-queue Base (Obsidian Bases) if it doesn't exist yet.
    Never overwrites it: the user may have customised the views.
    Returns True if the file was created.
    """
    if base_path.exists():
        return False
    folder = wiki_folder.as_posix()
    content = f"""filters:
  and:
    - file.inFolder({_yaml_str(folder)})
    - file.hasTag("summary")
views:
  - type: table
    name: A revisar
    filters:
      and:
        - note.status == "{STATUS_TO_REVIEW}"
    order:
      - file.name
      - note.date
      - note.source
      - note.status
  - type: table
    name: Todos os temas
    order:
      - file.name
      - note.date
      - note.status
      - note.source
"""
    base_path.parent.mkdir(parents=True, exist_ok=True)
    base_path.write_text(content, encoding="utf-8")
    return True


# ── Inbox ──────────────────────────────────────────────────────────────────────

INBOX_EXTENSIONS = {".pdf", ".txt", ".md"}


def find_unprocessed(vault: Path, ai_folder: str = "IA") -> list[Path]:
    """
    Files in {vault}/{ai_folder}/raw/ that no summary points to yet.

    A file counts as processed when a summary's ``original`` frontmatter links
    to it (written by ObsidianWriter). Hidden files and unsupported types are
    skipped. Sorted oldest first, so the inbox is processed in arrival order.
    """
    ai_dir = vault / (_safe_folder_name(ai_folder) if ai_folder else "IA")
    raw_dir = ai_dir / "raw"
    if not raw_dir.is_dir():
        return []

    processed: set[str] = set()
    for summary in (ai_dir / "wiki").glob("*/* — Resumo.md"):
        link = read_frontmatter(summary).get("original", "")
        if link.startswith("[[") and link.endswith("]]"):
            processed.add(link[2:-2])

    pending = []
    for path in raw_dir.rglob("*"):
        if not path.is_file() or path.name.startswith("."):
            continue
        if path.suffix.lower() not in INBOX_EXTENSIONS:
            continue
        if path.relative_to(vault).as_posix() not in processed:
            pending.append(path)
    return sorted(pending, key=lambda p: (p.stat().st_mtime, p.name))
