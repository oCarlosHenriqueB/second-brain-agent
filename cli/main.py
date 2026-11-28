"""
cli/main.py

Command-line interface for the Second Brain Agent.
This is a thin wrapper — it only handles argument parsing and delegates
all logic to core.pipeline and ingestion (loader chosen by file extension).

Writer selection:
    If OBSIDIAN_VAULT_PATH is set → ObsidianWriter (saves to the vault's AI area)
    Otherwise                     → FileWriter (saves to outputs/)

Usage:
    python -m cli.main --file artigo.txt --topic "RAG"
    python -m cli.main --file apostila.pdf --topic "Biologia" --pages 1-10
    python -m cli.main --inbox          # process everything new in {vault}/IA/raw/
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import typer
from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn

from core.models import ProcessResult
from core.pipeline import run
from core.writer import BaseWriter, FileWriter, ObsidianWriter, find_unprocessed, read_frontmatter
from ingestion import load

app = typer.Typer(add_completion=False)
console = Console()

# .env at the project root, so it is found no matter where the CLI is run from.
ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


def load_env(env_file: Path | None = None) -> bool:
    """
    Load settings from ``env_file`` into the environment.

    Variables already exported in the shell win over the file, so a one-off
    ``LLM_PROVIDER=mock python -m cli.main ...`` still works.
    Returns True if the file existed.

    Must run before providers are imported: tools/ollama_provider.py reads
    OLLAMA_MODEL etc. at import time (the routers import it lazily inside run()).
    """
    return load_dotenv(env_file or ENV_FILE, override=False)


def guess_topic(path: Path) -> str:
    """
    Topic for a file processed from the inbox: the ``title`` in a Markdown
    frontmatter (Obsidian Web Clipper writes one), otherwise the file name
    with dashes/underscores turned into spaces ("revolucao-industrial" →
    "Revolucao industrial").
    """
    if path.suffix.lower() == ".md":
        title = read_frontmatter(path).get("title", "").strip()
        if title:
            return title
    name = re.sub(r"[-_]+", " ", path.stem).strip()
    return name[:1].upper() + name[1:] if name else "Unknown"


@app.command()
def main(
    file: Path = typer.Option(None, "--file", "-f", help="Input file: .pdf, .txt or .md."),
    topic: str = typer.Option(None, "--topic", "-t", help="Topic label (default: from the file name)."),
    output_dir: Path = typer.Option("outputs", "--output-dir", "-o", help="Directory for output files (FileWriter only)."),
    pages: str = typer.Option(None, "--pages", "-p", help="PDF only: pages to read, e.g. 1-10 or 1-3,7."),
    inbox: bool = typer.Option(False, "--inbox", "-i", help="Process every new file in the vault's IA/raw/ folder."),
) -> None:
    """
    Process a file — or the whole inbox — into a summary and flashcards.
    """
    env_loaded = load_env()

    if inbox:
        if file or pages or topic:
            _fail("--inbox processes the whole IA/raw folder; don't combine it with --file, --topic or --pages.")
        _run_inbox(env_loaded)
        return

    if not file:
        _fail("Give a file with --file, or use --inbox.")
    ok = _process(file, topic or guess_topic(file), pages, output_dir, env_loaded)
    if not ok:
        raise typer.Exit(code=1)


# ── Inbox ──────────────────────────────────────────────────────────────────────

def _run_inbox(env_loaded: bool) -> None:
    vault = os.getenv("OBSIDIAN_VAULT_PATH")
    if not vault:
        _fail("--inbox needs OBSIDIAN_VAULT_PATH (set it in .env).")
    ai_folder = os.getenv("OBSIDIAN_AI_FOLDER", "IA")
    raw_dir = Path(vault) / ai_folder / "raw"

    pending = find_unprocessed(Path(vault), ai_folder)
    if not pending:
        console.print(f"[green]Inbox empty[/green] — nothing new in {raw_dir}")
        return

    console.print(Panel(
        f"[bold]Second Brain Agent — inbox[/bold]\n"
        f"{len(pending)} new file(s) in {raw_dir}:\n"
        + "\n".join(f"  • {p.name}" for p in pending)
    ))

    failed: list[str] = []
    for i, path in enumerate(pending, start=1):
        console.rule(f"[bold]{i}/{len(pending)}[/bold] {path.name}")
        if not _process(path, guess_topic(path), None, None, env_loaded, show_header=False):
            failed.append(path.name)

    done = len(pending) - len(failed)
    console.print(f"\n[bold green]Inbox done.[/bold green] {done} processed", end="")
    if failed:
        console.print(f" · [red]{len(failed)} failed:[/red] {', '.join(failed)}")
    else:
        console.print()


# ── One file ───────────────────────────────────────────────────────────────────

def _process(
    file: Path,
    topic: str,
    pages: str | None,
    output_dir: Path | None,
    env_loaded: bool,
    *,
    show_header: bool = True,
) -> bool:
    """Load, run the pipeline and write. Returns False (after printing why) on failure."""
    if show_header:
        console.print(Panel(
            f"[bold]Second Brain Agent[/bold]\n"
            f"Topic: [cyan]{topic}[/cyan]  |  File: [cyan]{file}[/cyan]"
        ))
    else:
        console.print(f"Topic: [cyan]{topic}[/cyan]")

    try:
        text = load(file, pages=pages)
    except (FileNotFoundError, ValueError) as e:
        console.print(f"[red]Error:[/red] {e}")
        return False

    word_count = len(text.split())
    page_note = f" (pages {pages})" if pages else ""
    console.print(f"[dim]Loaded {word_count:,} words from {file}{page_note}[/dim]")
    if word_count > 2_500:
        console.print("[dim]Long text: processed in parts — this can take several minutes.[/dim]")

    provider = os.getenv("LLM_PROVIDER", "ollama").lower()
    model = f" ({os.getenv('OLLAMA_MODEL', 'llama3.2:3b')})" if provider == "ollama" else ""
    env_note = ".env" if env_loaded else "no .env — using shell variables"
    console.print(f"[dim]Provider: {provider}{model} · {env_note}[/dim]\n")

    writer = _make_writer(file, topic, output_dir)

    try:
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
            transient=True,
        ) as progress:
            task = progress.add_task("Generating summary and flashcards...", total=None)
            result = run(text=text, topic=topic, writer=writer, source=f"{file.name}{page_note}")
            progress.remove_task(task)
    except (RuntimeError, ValueError) as e:
        console.print(f"[red]Error:[/red] {e}")
        return False

    _report(writer, result)
    return True


def _make_writer(file: Path, topic: str, output_dir: Path | None) -> BaseWriter:
    vault_path = os.getenv("OBSIDIAN_VAULT_PATH")
    if vault_path:
        writer = ObsidianWriter(
            vault_path=vault_path,
            topic=topic,
            source_file=file,
            ai_folder=os.getenv("OBSIDIAN_AI_FOLDER", "IA"),
        )
        console.print(f"[dim]Writer: ObsidianWriter → {writer.note_dir}/[/dim]\n")
        return writer
    return FileWriter(output_dir=output_dir or "outputs")


def _report(writer: BaseWriter, result: ProcessResult) -> None:
    console.print(f"[green]✓[/green] Summary saved    → {writer.summary_path}")
    console.print(f"[green]✓[/green] Flashcards saved → {writer.flashcards_path}")
    if isinstance(writer, ObsidianWriter):
        if writer.raw_path:
            console.print(f"[green]✓[/green] Original kept  → {writer.raw_path}")
        console.print(f"[green]✓[/green] Index updated  → {writer.index_path}")
        console.print(f"[dim]Review queue: {writer.review_base_path}[/dim]")
    console.print(
        f"\n[bold green]Done.[/bold green] "
        f"{result.summary.word_count} words in summary · "
        f"{result.flashcards.count} flashcards generated."
    )


def _fail(message: str) -> None:
    console.print(f"[red]Error:[/red] {message}")
    raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
