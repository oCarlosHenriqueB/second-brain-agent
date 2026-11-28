"""
cli/main.py

Command-line interface for the Second Brain Agent.
This is a thin wrapper — it only handles argument parsing and delegates
all logic to core.pipeline and ingestion (loader chosen by file extension).

Writer selection:
    If OBSIDIAN_VAULT_PATH is set → ObsidianWriter (saves to vault)
    Otherwise                     → FileWriter (saves to outputs/)

Usage:
    python -m cli.main --file artigo.txt --topic "RAG"
    python -m cli.main --file apostila.pdf --topic "Biologia" --pages 1-10
"""

from __future__ import annotations

import os
from pathlib import Path

import typer
from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn

from core.pipeline import run
from core.writer import FileWriter, ObsidianWriter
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


@app.command()
def main(
    file: Path = typer.Option(..., "--file", "-f", help="Input file: .pdf, .txt or .md."),
    topic: str = typer.Option("Unknown", "--topic", "-t", help="Topic label for the outputs."),
    output_dir: Path = typer.Option("outputs", "--output-dir", "-o", help="Directory for output files (FileWriter only)."),
    pages: str = typer.Option(None, "--pages", "-p", help="PDF only: pages to read, e.g. 1-10 or 1-3,7."),
) -> None:
    """
    Process a text file and generate a summary and flashcards.
    """
    env_loaded = load_env()

    console.print(Panel(
        f"[bold]Second Brain Agent[/bold]\n"
        f"Topic: [cyan]{topic}[/cyan]  |  File: [cyan]{file}[/cyan]"
    ))

    try:
        text = load(file, pages=pages)
    except (FileNotFoundError, ValueError) as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(code=1)

    word_count = len(text.split())
    page_note = f" (pages {pages})" if pages else ""
    console.print(f"[dim]Loaded {word_count:,} words from {file}{page_note}[/dim]")
    if word_count > 2_500:
        console.print("[dim]Long text: processed in parts — this can take several minutes.[/dim]")

    provider = os.getenv("LLM_PROVIDER", "ollama").lower()
    model = f" ({os.getenv('OLLAMA_MODEL', 'llama3.2')})" if provider == "ollama" else ""
    env_note = ".env" if env_loaded else "no .env — using shell variables"
    console.print(f"[dim]Provider: {provider}{model} · {env_note}[/dim]\n")

    vault_path = os.getenv("OBSIDIAN_VAULT_PATH")
    if vault_path:
        writer = ObsidianWriter(
            vault_path=vault_path,
            topic=topic,
            source_file=file,
            ai_folder=os.getenv("OBSIDIAN_AI_FOLDER", "IA"),
        )
        console.print(f"[dim]Writer: ObsidianWriter → {writer.note_dir}/[/dim]\n")
    else:
        writer = FileWriter(output_dir=output_dir)

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
        transient=True,
    ) as progress:
        task = progress.add_task("Generating summary and flashcards...", total=None)
        result = run(text=text, topic=topic, writer=writer, source=f"{file.name}{page_note}")
        progress.remove_task(task)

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


if __name__ == "__main__":
    app()
