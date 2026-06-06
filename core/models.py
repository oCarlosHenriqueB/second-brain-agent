"""
core/models.py

Domain models for the Second Brain Agent.
These dataclasses are the shared language between pipeline, tools and writers.
No external dependencies — pure Python.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Summary:
    """The result of summarizing a text."""
    text: str
    word_count: int


class Flashcard:
    """A single flashcard with a question and an answer."""

    def __init__(self, front: str, back: str) -> None:
        self.front = front.strip()
        self.back = back.strip()

    def to_markdown(self) -> str:
        return f"**Q:** {self.front}\n**A:** {self.back}"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Flashcard):
            return NotImplemented
        return self.front == other.front and self.back == other.back

    def __repr__(self) -> str:
        return f"Flashcard(front={self.front!r}, back={self.back!r})"


@dataclass
class FlashcardDeck:
    """A collection of flashcards generated from a text."""
    cards: list[Flashcard]
    markdown: str

    @property
    def count(self) -> int:
        return len(self.cards)


@dataclass
class ProcessResult:
    """The full output produced by the pipeline for a given input."""
    topic: str
    source: str
    summary: Summary
    flashcards: FlashcardDeck
    created_at: datetime = field(default_factory=datetime.now)
