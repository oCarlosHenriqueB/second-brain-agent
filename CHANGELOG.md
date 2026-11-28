# Changelog

All notable changes to this project will be documented in this file.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).
This project adheres to [Semantic Versioning](https://semver.org/).

---

## [3.1.0] — 2026-11-28

### Added
- `--inbox` / `-i` — processes every file in `{vault}/IA/raw/` that no summary links to yet (`find_unprocessed` in `core/writer.py`); oldest first, subfolders included, hidden and unsupported files skipped
- One failing file (e.g. scanned PDF) is reported and doesn't stop the rest; it stays in the inbox for the next run
- Topic from a Markdown `title` frontmatter (Obsidian Web Clipper) or from the file name; `--topic` is now optional for `--file` too
- `.md` inputs: leading YAML frontmatter is removed before the text reaches the model
- `tests/test_inbox.py`

### Changed
- Folder/note names turn `": "` into `" - "` ("Agentes de IA: o ciclo" → "Agentes de IA - o ciclo")

### Fixed
- Flashcard de-duplication dropped distinct questions that all mention the topic ("O que é um agente de IA?" swallowed "Qual é o papel do LLM em um agente de IA?"): the "contained question" rule now needs 3+ content words. Same 111-word text: 5 cards again (was 1)

---

## [3.0.0] — 2026-11-28

### Added

**PDF input**
- `ingestion/pdf.py` — reads the PDF text layer with `pypdf`; joins hyphenated line breaks and drops bare page numbers
- `--pages` / `-p` — 1-based page selection (`5`, `1-10`, `1-3,7,10-12`)
- Clear errors for scanned PDFs (no text layer), password-protected and unreadable files
- `ingestion.load()` — picks the loader by extension (`.pdf` → PDF, others → text); `.md` now accepted

**Long texts (Ollama)**
- Texts over `OLLAMA_CHUNK_WORDS` (default 2,500) are processed in parts split on paragraph boundaries
- Summary has one `## Parte N/M` section per part
- Flashcards are shared across parts in proportion to their size, without repeats
- CLI warns that long texts take several minutes

**Tests**
- `tests/test_ingestion.py` — PDF loading, page selection, routing
- `tests/pdf_factory.py` — builds small PDFs on the fly (no binary fixtures)
- Chunking tests in `tests/test_ollama_provider.py`; PDF + `--pages` CLI tests

**Output quality (Ollama)** — from a real 4,500-word run that gave 5–9 of 12 cards
- Flashcards are generated from ~700-word windows (`OLLAMA_CARD_WINDOW_WORDS`) instead of 2,500-word parts, so the model stays on specific content; each window asks for one extra card and a shortfall moves on to the next window
- Rephrased questions count as repeats ("O que é a diferença entre X e Y?" ≈ "Diferença entre X e Y?") — word-overlap similarity with simple 6-letter stems
- Repeated or rephrased summary bullets are dropped, as are blank lines between bullets
- Default model is `llama3.2:3b` (the bare `llama3.2` tag may not be installed)

**AI area in the Obsidian vault**
- Notes go to `{vault}/IA/wiki/<Tema>/` instead of the vault root; the user's own notes are never touched
- Originals are copied once to `{vault}/IA/raw/` (same file stored once, name clashes get `-2`) and linked from both notes
- Frontmatter adds `tema`, `autor: ia`, `status: a-revisar`, `original`
- Summary ends with an **O que eu entendi** section for the user; it survives reprocessing
- `IA/wiki/Índice.md` — every topic, newest first, with status and source; rebuilt on each run
- `IA/Fila de revisão.base` — Obsidian Base listing notes still `a-revisar`; created once, never overwritten
- `OBSIDIAN_AI_FOLDER` to rename the area (default `IA`)

### Changed
- Obsidian output moved from `{vault}/<Tema>/` to `{vault}/IA/wiki/<Tema>/`
- `source` in note frontmatter is the file name (plus pages, when given) instead of the full path

---

## [2.0.0] — 2026-06-06

### Added

**ObsidianWriter**
- `core/writer.py` — new `ObsidianWriter` class implementing `BaseWriter`
- Saves outputs directly into an Obsidian vault as `{vault}/{topic}/{topic} — Resumo.md` and `{topic} — Flashcards.md`
- Note names carry the topic so they stay distinct in Obsidian's quick switcher, search and `[[links]]`; each note links to the other
- Generates YAML frontmatter in each file: `title`, `date`, `tags`, `source`
- Activated automatically when `OBSIDIAN_VAULT_PATH` is set in the environment

**Provider system**
- `tools/base.py` — `SummarizeProvider` and `FlashcardProvider` Protocols
- `tools/anthropic_provider.py` — Anthropic Claude implementation
- `tools/ollama_provider.py` — Ollama local implementation (default, free)
- `tools/mock_provider.py` — deterministic mock for tests and CI
- `tools/summarizer.py` and `tools/flashcard_generator.py` refactored as routers
- Provider selected via `LLM_PROVIDER` environment variable

**CLI improvements**
- `cli/main.py` — automatic writer selection: `ObsidianWriter` if `OBSIDIAN_VAULT_PATH` is set, `FileWriter` otherwise
- Writer destination shown in output

**Tests**
- `tests/test_writer.py` — `ObsidianWriter` and `FileWriter` tests (folder layout, frontmatter, escaping, unsafe topics)

**Configuration**
- `.env.example` — documented `OBSIDIAN_VAULT_PATH`, `LLM_PROVIDER`, `OLLAMA_BASE_URL`, `OLLAMA_MODEL`

**Ollama output quality** (validation phase findings)
- Prompts written in the input language (Portuguese or English, detected by stopwords) instead of "match the input language", which small models ignored
- Flashcards requested as JSON via Ollama structured outputs; falls back to the `**Q:**/**A:**` format
- Asks again (up to 2 times) for missing cards, listing existing questions to avoid repeats; duplicates are dropped
- Card count also scales down for very short texts (~1 per 20 words, minimum 3) so cards aren't padded
- Summary is a bullet list capped by text length (~1 bullet per 40 words, 3–12) and told to cover the whole text
- Low temperature (0.2 / 0.3) and `num_ctx` 8192 (`OLLAMA_NUM_CTX`) so long texts are not silently truncated
- Recommended model is now `llama3.2:3b`
- `tests/test_ollama_provider.py` — provider tests with the HTTP call mocked
- `tests/test_cli.py` — `.env` loading, precedence, and an end-to-end CLI run

### Fixed
- CLI now loads `.env` from the project root (it was documented but never read); shell variables still win. The run shows the active provider/model and whether `.env` was found
- `ObsidianWriter` — quotes in topic or source no longer break the YAML frontmatter
- `ObsidianWriter` — topics with `/`, `..` or other unsafe characters map to a single folder inside the vault
- `core/models.Flashcard` — added `to_markdown()` method and whitespace stripping in `__init__`
- `tests/test_summarizer.py` — rewritten to use `LLM_PROVIDER=mock`; removed stale `anthropic` patches
- `tests/test_flashcard_generator.py` — rewritten to use `LLM_PROVIDER=mock`; imports `Flashcard` from `core.models`

### Architectural decisions
- `core/pipeline.py` was not modified — Rule #3 and Rule #5 enforced
- `Flashcard` consolidated as single source of truth in `core/models.py`
- `tools/base.py` uses `core.models.Flashcard` to avoid circular imports
- Provider routing happens inside `tools/` — core layer is unaware

---

## [1.0.0] — 2026-06-06

### Added

**Core layer**
- `core/models.py` — domain models: `Summary`, `Flashcard`, `FlashcardDeck`, `ProcessResult`
- `core/pipeline.py` — central orchestration: `run(text, topic, writer) → ProcessResult`
- `core/writer.py` — output adapter abstraction: `BaseWriter` (ABC) + `FileWriter`

**Ingestion layer**
- `ingestion/text.py` — plain text file loader: `load(path) → str`

**Tools layer**
- `tools/summarizer.py` — generates a summary from text via Anthropic API
- `tools/flashcard_generator.py` — generates flashcards from text via Anthropic API; quantity scales dynamically with word count (8 / 12 / 20 cards)

**CLI**
- `cli/main.py` — thin command-line wrapper; delegates all logic to `core.pipeline`
- Flags: `--file`, `--topic`, `--output-dir`

**Tests**
- `tests/test_summarizer.py` — unit tests, all LLM calls mocked
- `tests/test_flashcard_generator.py` — unit tests, all LLM calls mocked
- `tests/test_pipeline.py` — unit tests including Rule #5 enforcement

**Documentation**
- `ARCHITECTURE.md` — 5 architectural rules, dependency flow, decisions log, versioning roadmap
- `README.md` — setup instructions, usage, options table, roadmap

### Architectural decisions
- Dependencies flow downward only: `cli → core → tools`
- `core/` never imports LLM SDKs (Rule #5)
- `pipeline.py` receives writer via dependency injection — no filesystem knowledge (Rule #3)
- No premature abstractions: `LLMProvider` deferred to V4+ (Rule #2)

### Known limitations
- Only plain text (`.txt`) is supported as input
- Single output format: Markdown files
- Single LLM provider: Anthropic Claude

---

## [Unreleased] — Validation Phase

> No new features will be added until real-world usage data justifies them.

### In progress
- Daily use with real articles and study materials
- Quality assessment of summaries and flashcards inside Obsidian
- Logging of observed issues and improvement opportunities

### Planned — V4
- `ingestion/youtube.py` — YouTube transcripts as input
- `ingestion/web.py` — web pages as input

### Planned — V5
- ChromaDB integration — semantic memory and cross-note connections
