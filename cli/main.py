"""
cli/main.py

Command-line interface for the Second Brain Agent.
This is a thin wrapper — it only handles argument parsing and delegates
all logic to core.pipeline and ingestion.text.

Writer selection:
    If OBSIDIAN_VAULT_PATH is set → ObsidianWriter (saves to vault)
    Otherwise                     → FileWriter (saves to outputs/)

Usage:
    python -m cli.main --file artigo.txt --topic "RAG"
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
from ingestion.text import load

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
    file: Path = typer.Option(..., "--file", "-f", help="Path to the input text file."),
    topic: str = typer.Option("Unknown", "--topic", "-t", help="Topic label for the outputs."),
    output_dir: Path = typer.Option("outputs", "--output-dir", "-o", help="Directory for output files (FileWriter only)."),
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
        text = load(file)
    except (FileNotFoundError, ValueError) as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(code=1)

    word_count = len(text.split())
    console.print(f"[dim]Loaded {word_count:,} words from {file}[/dim]")

    provider = os.getenv("LLM_PROVIDER", "ollama").lower()
    model = f" ({os.getenv('OLLAMA_MODEL', 'llama3.2')})" if provider == "ollama" else ""
    env_note = ".env" if env_loaded else "no .env — using shell variables"
    console.print(f"[dim]Provider: {provider}{model} · {env_note}[/dim]\n")

    vault_path = os.getenv("OBSIDIAN_VAULT_PATH")
    if vault_path:
        writer = ObsidianWriter(vault_path=vault_path, topic=topic)
        dest = f"{writer.note_dir}/"
        console.print(f"[dim]Writer: ObsidianWriter → {dest}[/dim]\n")
    else:
        writer = FileWriter(output_dir=output_dir)
        dest = f"{output_dir}/"

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
        transient=True,
    ) as progress:
        task = progress.add_task("Generating summary and flashcards...", total=None)
        result = run(text=text, topic=topic, writer=writer, source=str(file))
        progress.remove_task(task)

    console.print(f"[green]✓[/green] Summary saved    → {dest}summary.md")
    console.print(f"[green]✓[/green] Flashcards saved → {dest}flashcards.md")
    console.print(
        f"\n[bold green]Done.[/bold green] "
        f"{result.summary.word_count} words in summary · "
        f"{result.flashcards.count} flashcards generated."
    )


if __name__ == "__main__":
    app()
