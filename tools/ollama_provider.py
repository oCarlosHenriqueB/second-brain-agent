"""
tools/ollama_provider.py

Ollama local implementation of SummarizeProvider and FlashcardProvider.
Requires: Ollama running locally at http://localhost:11434.

Setup:
    brew install ollama
    ollama pull llama3.2       # ~2GB, recommended for M1
    ollama serve               # starts the local server

This module is selected when LLM_PROVIDER=ollama (default).
"""

from __future__ import annotations

import json
import os
import re
import urllib.request
from urllib.error import HTTPError, URLError

from core.models import Flashcard

# ── Constants ──────────────────────────────────────────────────────────────────

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
DEFAULT_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2")

_THRESHOLDS = [(1_500, 8), (5_000, 12)]
_LONG_COUNT = 20

SUMMARY_PROMPT = (
    "You are a concise summarization assistant. "
    "Return only the summary — no preamble, no commentary. "
    "Preserve the key facts, main arguments, and important details. "
    "Match the language of the input text.\n\n"
    "Summarize the following text.\n\n---\n\n{text}"
)

FLASHCARD_PROMPT = (
    "You are a study-material expert. Generate exactly {count} flashcards "
    "covering the most important concepts in the text below.\n"
    "Rules:\n"
    "- Each flashcard has a FRONT (question or term) and a BACK (answer or definition).\n"
    "- Be concise: front ≤ 15 words, back ≤ 40 words.\n"
    "- Prefer questions that test understanding, not just recall.\n"
    "- Match the language of the input text.\n"
    "- Output ONLY the flashcards in this exact format:\n\n"
    "**Q:** <question>\n**A:** <answer>\n\n"
    "---\n\n{text}"
)


# ── Summarize ──────────────────────────────────────────────────────────────────

def summarize(text: str) -> str:
    """Summarize ``text`` using a local Ollama model."""
    if not text or not text.strip():
        raise ValueError("Input text must not be empty.")

    prompt = SUMMARY_PROMPT.format(text=text)
    return _call_ollama(prompt).strip()


# ── Flashcards ─────────────────────────────────────────────────────────────────

def generate_flashcards(text: str) -> tuple[list[Flashcard], str]:
    """Generate flashcards from ``text`` using a local Ollama model."""
    if not text or not text.strip():
        raise ValueError("Input text must not be empty.")

    word_count = len(text.split())
    target_count = _target_count(word_count)

    prompt = FLASHCARD_PROMPT.format(count=target_count, text=text)
    raw = _call_ollama(prompt).strip()

    cards = _parse_markdown(raw)
    return cards, _format_markdown(cards, word_count, target_count)


# ── Ollama HTTP client ─────────────────────────────────────────────────────────

def _call_ollama(prompt: str) -> str:
    """Send a prompt to the Ollama /api/generate endpoint and return the response."""
    url = f"{OLLAMA_BASE_URL}/api/generate"
    payload = json.dumps({
        "model": DEFAULT_MODEL,
        "prompt": prompt,
        "stream": False,
    }).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            return body.get("response", "")
    except HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            f"Ollama returned HTTP {e.code} for model '{DEFAULT_MODEL}'.\n"
            f"Detail: {detail}\n"
            f"Tip: run 'ollama list' to confirm the model is available."
        ) from e
    except URLError as e:
        raise RuntimeError(
            f"Could not connect to Ollama at {OLLAMA_BASE_URL}. "
            "Make sure Ollama is running: 'brew services start ollama'"
        ) from e


# ── Helpers ────────────────────────────────────────────────────────────────────

def _target_count(word_count: int) -> int:
    for threshold, count in _THRESHOLDS:
        if word_count < threshold:
            return count
    return _LONG_COUNT


def _parse_markdown(raw: str) -> list[Flashcard]:
    pattern = re.compile(
        r"\*\*Q:\*\*\s*(.+?)\s*\n\s*\*\*A:\*\*\s*(.+?)(?=\n\s*\*\*Q:\*\*|\Z)",
        re.DOTALL,
    )
    return [Flashcard(front=q.strip(), back=a.strip()) for q, a in pattern.findall(raw)]


def _format_markdown(cards: list[Flashcard], word_count: int, target_count: int) -> str:
    size = "short" if word_count < 1_500 else "medium" if word_count < 5_000 else "long"
    lines = [
        "## Flashcards\n",
        f"> **{len(cards)} cards** · {size} text ({word_count:,} words) · target: {target_count}\n",
    ]
    for i, card in enumerate(cards, start=1):
        lines.append(f"\n### Card {i}\n")
        lines.append(f"**Q:** {card.front}\n**A:** {card.back}")
    return "\n".join(lines)
