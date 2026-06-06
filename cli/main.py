"""
cli/main.py

Command-line interface for the Second Brain Agent.
This is a thin wrapper — it only handles argument parsing and delegates
all logic to core.pipeline and ingestion.text.

Usage:
    python -m cli.main --file artigo.txt --topic "RAG"
"""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn

from core.pipeline import run
from core.writer import FileWriter
from ingestion.text import load

app = typer.Typer(add_completion=False)
console = Console()


@app.command()
def main(
    file: Path = typer.Option(..., "--file", "-f", help="Path to the input text file."),
    topic: str = typer.Option("Unknown", "--topic", "-t", help="Topic label for the outputs."),
    output_dir: Path = typer.Option("outputs", "--output-dir", "-o", help="Directory for output files."),
) -> None:
    """
    Process a text file and generate a summary and flashcards.
    """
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
    console.print(f"[dim]Loaded {word_count:,} words from {file}[/dim]\n")

    writer = FileWriter(output_dir=output_dir)

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
        transient=True,
    ) as progress:
        task = progress.add_task("Generating summary and flashcards...", total=None)
        result = run(text=text, topic=topic, writer=writer, source=str(file))
        progress.remove_task(task)

    console.print(f"[green]✓[/green] Summary saved    → {output_dir}/summary.md")
    console.print(f"[green]✓[/green] Flashcards saved → {output_dir}/flashcards.md")
    console.print(
        f"\n[bold green]Done.[/bold green] "
        f"{result.summary.word_count} words in summary · "
        f"{result.flashcards.count} flashcards generated."
    )


if __name__ == "__main__":
    app()
