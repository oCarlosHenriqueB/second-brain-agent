"""
tools/ollama_provider.py

Ollama local implementation of SummarizeProvider and FlashcardProvider.
Requires: Ollama running locally at http://localhost:11434.

Setup:
    brew install ollama
    ollama pull llama3.2       # 3B, ~2GB — recommended (fits 8GB RAM)
    ollama serve               # starts the local server

This module is selected when LLM_PROVIDER=ollama (default).

Why the prompts look like this (validation phase, 2026-11):
    Small local models ignore "match the input language" and often return fewer
    cards than asked. So we detect the language ourselves and write the prompt in
    it, ask for flashcards as JSON (Ollama structured outputs), use a low
    temperature, and ask again for the missing cards when the model falls short.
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
DEFAULT_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:3b")

_THRESHOLDS = [(1_500, 8), (5_000, 12)]
_LONG_COUNT = 20

# Ollama's default context window (2–4k tokens) silently truncates long inputs.
_NUM_CTX = int(os.getenv("OLLAMA_NUM_CTX", "8192"))
_TIMEOUT_S = 300
_MAX_EXTRA_ATTEMPTS = 2

# Flashcards come from small windows of the text: a 3B model asked about 2,500 words
# drifts to generic definitions and repeats itself; ~700 words keeps it on the details.
_CARD_WINDOW_WORDS = int(os.getenv("OLLAMA_CARD_WINDOW_WORDS", "700"))
# Ask for one extra card per window: duplicates get filtered out afterwards.
_OVERASK = 1
# Questions / bullets sharing this much vocabulary count as the same idea.
_SAME_QUESTION = 0.6
_SAME_BULLET = 0.7

# Very short texts can't support 8 good cards: ~1 card per 20 words, minimum 3.
_WORDS_PER_CARD = 20
_MIN_CARDS = 3

# Summary size: ~1 bullet per 40 words, between 3 and 12 bullets.
_WORDS_PER_BULLET = 40
_MIN_BULLETS = 3
_MAX_BULLETS = 12

# Long texts (e.g. PDFs) are processed in parts that fit the context window.
# ~2,500 words ≈ 4k tokens in Portuguese, leaving room for the prompt and the reply.
_CHUNK_WORDS = int(os.getenv("OLLAMA_CHUNK_WORDS", "2500"))
_PART_LABEL = {"pt": "Parte", "en": "Part"}

_STOPWORDS = {
    "pt": {"o", "a", "os", "as", "de", "do", "da", "dos", "das", "em", "no", "na",
           "um", "uma", "que", "é", "para", "com", "não", "por", "mais", "como",
           "se", "ao", "ou", "seu", "sua", "são", "pode", "também"},
    "en": {"the", "of", "and", "to", "in", "is", "that", "for", "it", "with", "as",
           "on", "be", "by", "this", "are", "or", "an", "from", "can", "not", "which"},
}

PROMPTS = {
    "pt": {
        "summary": (
            "Você é um assistente que faz resumos para estudo.\n"
            "Resuma o texto abaixo em português do Brasil.\n"
            "Regras:\n"
            "- Cubra TODAS as ideias principais do texto, do início ao fim, não só o primeiro parágrafo.\n"
            "- Escreva no máximo {bullets} tópicos (uma linha começando com '- ' por ideia).\n"
            "- Reescreva com suas palavras e junte ideias relacionadas; não copie frases do texto.\n"
            "- O resumo deve ser bem mais curto que o texto original.\n"
            "- Use apenas informações do texto. Não invente nada.\n"
            "- Responda somente com o resumo, sem introdução nem comentários.\n\n"
            "Texto:\n---\n{text}\n---"
        ),
        "flashcards": (
            "Você cria flashcards para estudo.\n"
            "Crie exatamente {count} flashcards em português do Brasil sobre os conceitos "
            "mais importantes do texto abaixo.\n"
            "Regras:\n"
            "- 'front': uma pergunta curta (até 15 palavras).\n"
            "- 'back': a resposta (até 40 palavras), baseada apenas no texto.\n"
            "- Prefira perguntas que testem entendimento, não só memorização.\n"
            "- Cada flashcard deve cobrir uma ideia diferente.\n"
            "{avoid}"
            "Responda em JSON: {{\"cards\": [{{\"front\": \"...\", \"back\": \"...\"}}]}}\n\n"
            "Texto:\n---\n{text}\n---"
        ),
        "avoid": "- NÃO repita estas perguntas, que já existem:\n{questions}\n",
    },
    "en": {
        "summary": (
            "You write study summaries.\n"
            "Summarize the text below in English.\n"
            "Rules:\n"
            "- Cover ALL the main ideas, from beginning to end, not only the first paragraph.\n"
            "- Write at most {bullets} bullet points (one line starting with '- ' per idea).\n"
            "- Rephrase in your own words and merge related ideas; do not copy sentences.\n"
            "- The summary must be much shorter than the original text.\n"
            "- Use only information from the text. Do not invent anything.\n"
            "- Reply with the summary only, no preamble or commentary.\n\n"
            "Text:\n---\n{text}\n---"
        ),
        "flashcards": (
            "You create study flashcards.\n"
            "Create exactly {count} flashcards in English about the most important "
            "concepts in the text below.\n"
            "Rules:\n"
            "- 'front': a short question (up to 15 words).\n"
            "- 'back': the answer (up to 40 words), based only on the text.\n"
            "- Prefer questions that test understanding, not just recall.\n"
            "- Each flashcard must cover a different idea.\n"
            "{avoid}"
            "Reply in JSON: {{\"cards\": [{{\"front\": \"...\", \"back\": \"...\"}}]}}\n\n"
            "Text:\n---\n{text}\n---"
        ),
        "avoid": "- Do NOT repeat these questions, which already exist:\n{questions}\n",
    },
}

FLASHCARD_SCHEMA = {
    "type": "object",
    "properties": {
        "cards": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"front": {"type": "string"}, "back": {"type": "string"}},
                "required": ["front", "back"],
            },
        }
    },
    "required": ["cards"],
}


# ── Summarize ──────────────────────────────────────────────────────────────────

def summarize(text: str) -> str:
    """Summarize ``text`` using a local Ollama model."""
    if not text or not text.strip():
        raise ValueError("Input text must not be empty.")

    lang = _detect_language(text)
    chunks = _split_chunks(text)
    if len(chunks) == 1:
        return _summarize_chunk(text, lang)

    # Long text: one section per part, so details from every part survive.
    label = _PART_LABEL[lang]
    sections = [
        f"## {label} {i}/{len(chunks)}\n\n{_summarize_chunk(chunk, lang)}"
        for i, chunk in enumerate(chunks, start=1)
    ]
    return "\n\n".join(sections)


def _summarize_chunk(chunk: str, lang: str) -> str:
    prompt = PROMPTS[lang]["summary"].format(text=chunk, bullets=_max_bullets(len(chunk.split())))
    return _dedupe_bullets(_call_ollama(prompt, temperature=0.2))


def _dedupe_bullets(summary: str) -> str:
    """Drop bullets that repeat an earlier one and the blank lines between bullets."""
    kept: list[str] = []
    seen: list[set[str]] = []
    for line in summary.strip().splitlines():
        if not line.strip():
            continue
        if line.lstrip().startswith(("- ", "* ")):
            words = _content_words(line)
            if any(_similar(words, other) >= _SAME_BULLET for other in seen):
                continue
            seen.append(words)
        kept.append(line.rstrip())
    return "\n".join(kept)


# ── Flashcards ─────────────────────────────────────────────────────────────────

def generate_flashcards(text: str) -> tuple[list[Flashcard], str]:
    """Generate flashcards from ``text`` using a local Ollama model."""
    if not text or not text.strip():
        raise ValueError("Input text must not be empty.")

    word_count = len(text.split())
    target_count = _target_count(word_count)
    lang = _detect_language(text)

    windows = _split_chunks(text, _CARD_WINDOW_WORDS)
    quotas = _split_quota(target_count, [len(w.split()) for w in windows])
    # A single window may retry; with many windows, a shortfall moves on to the next one.
    attempts = 1 + _MAX_EXTRA_ATTEMPTS if len(windows) == 1 else 1

    cards: list[Flashcard] = []
    goal = 0
    for window, quota in zip(windows, quotas):
        goal += quota
        for _ in range(attempts):
            missing = goal - len(cards)
            if missing <= 0:
                break
            ask = missing + (_OVERASK if len(windows) > 1 else 0)
            prompt = _flashcard_prompt(window, ask, lang, existing=cards)
            raw = _call_ollama(prompt, temperature=0.3, schema=FLASHCARD_SCHEMA)
            cards = _merge_unique(cards, _parse_cards(raw))[:goal]

    cards = cards[:target_count]
    return cards, _format_markdown(cards, word_count, target_count)


def _flashcard_prompt(text: str, count: int, lang: str, existing: list[Flashcard]) -> str:
    templates = PROMPTS[lang]
    avoid = ""
    if existing:
        questions = "\n".join(f"  - {c.front}" for c in existing)
        avoid = templates["avoid"].format(questions=questions)
    return templates["flashcards"].format(count=count, text=text, avoid=avoid)


# ── Ollama HTTP client ─────────────────────────────────────────────────────────

def _call_ollama(prompt: str, *, temperature: float, schema: dict | None = None) -> str:
    """Send a prompt to the Ollama /api/generate endpoint and return the response."""
    url = f"{OLLAMA_BASE_URL}/api/generate"
    body: dict = {
        "model": DEFAULT_MODEL,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": temperature, "num_ctx": _NUM_CTX},
    }
    if schema is not None:
        body["format"] = schema

    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=_TIMEOUT_S) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("response", "")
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

def _detect_language(text: str) -> str:
    """Return 'pt' or 'en' by counting common stopwords. Defaults to 'pt' on ties."""
    words = re.findall(r"[a-zà-ú]+", text.lower())
    scores = {lang: sum(w in stop for w in words) for lang, stop in _STOPWORDS.items()}
    return "en" if scores["en"] > scores["pt"] else "pt"


def _split_chunks(text: str, max_words: int | None = None) -> list[str]:
    """
    Split ``text`` into parts of at most ``max_words`` words, on paragraph
    boundaries when possible. Short texts come back as a single part.
    """
    max_words = max_words or _CHUNK_WORDS
    if len(text.split()) <= max_words:
        return [text]

    chunks: list[str] = []
    current: list[str] = []
    size = 0
    for para in re.split(r"\n\s*\n", text):
        words = para.split()
        if not words:
            continue
        piece = para.strip()
        # A single paragraph larger than a part is cut by words.
        while len(words) > max_words:
            if current:
                chunks.append("\n\n".join(current))
                current, size = [], 0
            chunks.append(" ".join(words[:max_words]))
            words = words[max_words:]
            piece = " ".join(words)
        if size + len(words) > max_words and current:
            chunks.append("\n\n".join(current))
            current, size = [], 0
        if not words:
            continue
        current.append(piece)
        size += len(words)
    if current:
        chunks.append("\n\n".join(current))
    return chunks


def _split_quota(total: int, weights: list[int]) -> list[int]:
    """Share ``total`` cards across parts in proportion to their size (largest remainder)."""
    if len(weights) == 1:
        return [total]
    whole = sum(weights)
    raw = [total * w / whole for w in weights]
    quotas = [int(r) for r in raw]
    by_remainder = sorted(range(len(raw)), key=lambda i: raw[i] - quotas[i], reverse=True)
    for i in by_remainder[: total - sum(quotas)]:
        quotas[i] += 1
    return quotas


def _target_count(word_count: int) -> int:
    for threshold, count in _THRESHOLDS:
        if word_count < threshold:
            return min(count, max(_MIN_CARDS, word_count // _WORDS_PER_CARD))
    return _LONG_COUNT


def _max_bullets(word_count: int) -> int:
    return max(_MIN_BULLETS, min(_MAX_BULLETS, word_count // _WORDS_PER_BULLET))


def _parse_cards(raw: str) -> list[Flashcard]:
    """Parse the JSON reply; fall back to the **Q:**/**A:** format if it isn't JSON."""
    try:
        data = json.loads(raw)
        items = data.get("cards", []) if isinstance(data, dict) else []
        cards = [
            Flashcard(front=str(item["front"]), back=str(item["back"]))
            for item in items
            if isinstance(item, dict) and item.get("front") and item.get("back")
        ]
        if cards:
            return cards
    except (json.JSONDecodeError, KeyError, TypeError):
        pass
    return _parse_markdown(raw)


def _merge_unique(existing: list[Flashcard], new: list[Flashcard]) -> list[Flashcard]:
    """
    Append cards that ask something new. A question counts as a repeat when it
    shares most of its content words with an earlier one ("O que é a diferença
    entre X e Y?" ≈ "Diferença entre X e Y?").
    """
    seen = [_content_words(c.front) for c in existing]
    merged = list(existing)
    for card in new:
        words = _content_words(card.front)
        if not words or any(_similar(words, other) >= _SAME_QUESTION for other in seen):
            continue
        seen.append(words)
        merged.append(card)
    return merged


# Words that carry no topic: articles, prepositions, question words.
_FILLER = set().union(*_STOPWORDS.values()) | {
    "que", "qual", "quais", "quem", "quando", "onde", "porque", "por", "pelo", "pela",
    "nos", "nas", "um", "uns", "umas", "seu", "seus", "suas", "isso", "esse", "essa",
    "este", "esta", "ser", "ter", "há", "e", "é",
    "what", "which", "who", "when", "where", "why", "how", "does", "do", "is", "are",
}


def _content_words(text: str) -> set[str]:
    """Topic words, cut to 6 letters so "indexa"/"indexar"/"indexação" match."""
    return {w[:6] for w in re.findall(r"\w+", text.lower()) if w not in _FILLER}


def _similar(a: set[str], b: set[str]) -> float:
    """
    How much two word sets overlap, 0–1. Jaccard similarity, except that a set
    of 3+ words fully contained in the other counts as the same idea.
    Not for 2 words: in a text about "agentes de IA" almost every question
    contains {agente, ia}, and treating those as repeats dropped real cards.
    """
    if not a or not b:
        return 0.0
    shared = len(a & b)
    if shared == min(len(a), len(b)) >= 3:
        return 1.0
    return shared / len(a | b)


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
