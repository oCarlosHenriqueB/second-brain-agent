# Changelog

All notable changes to this project will be documented in this file.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).
This project adheres to [Semantic Versioning](https://semver.org/).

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
- `tests/test_summarizer.py` — 7 unit tests, all LLM calls mocked
- `tests/test_flashcard_generator.py` — 13 unit tests, all LLM calls mocked
- `tests/test_pipeline.py` — 8 unit tests including Rule #5 enforcement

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

## [Unreleased]

### Planned — V2
- `ObsidianWriter` — saves outputs directly to an Obsidian vault

### Planned — V3
- `ingestion/pdf.py` — PDF as input source

### Planned — V4
- `ingestion/youtube.py` — YouTube transcripts as input
- `ingestion/web.py` — web pages as input

### Planned — V5
- ChromaDB integration — semantic memory and cross-note connections
