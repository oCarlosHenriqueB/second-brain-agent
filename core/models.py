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


@dataclass
class Flashcard:
    """A single flashcard with a question and an answer."""
    front: str
    back: str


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
