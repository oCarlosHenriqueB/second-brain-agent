# Second Brain Agent

> Transform consumed content into structured, reusable knowledge — locally, for free.

An AI-powered personal knowledge agent that reads a PDF or text file and produces a summary and flashcards, saved as Markdown files ready for Obsidian, Notion, or any note-taking tool.

---

## Demo

```bash
python3 -m cli.main --topic "RAG" --file artigo.txt
```

```
╭─────────────────────────────────────╮
│ Second Brain Agent                  │
│ Topic: RAG  |  File: artigo.txt     │
╰─────────────────────────────────────╯
Loaded 312 words from artigo.txt

✓ Summary saved    → outputs/summary.md
✓ Flashcards saved → outputs/flashcards.md

Done. 42 words in summary · 8 flashcards generated.
```

---

## Features

- **Summary** — concise, preserves key concepts, matches the input language
- **Flashcards** — quantity scales with text length (8 / 12 / 20 cards)
- **Obsidian integration** — saves directly to your vault with YAML frontmatter
- **Multiple LLM providers** — Ollama (free, local), Anthropic, or Mock for CI
- **Markdown output** — works with Obsidian, Notion, Logseq, and any editor

---

## Architecture

```
second-brain-agent/
├── core/                    # Business logic — no LLM SDKs, no interface coupling
│   ├── models.py            # Domain models: Summary, FlashcardDeck, ProcessResult
│   ├── pipeline.py          # Orchestration: text → ProcessResult
│   └── writer.py            # Output adapters: BaseWriter + FileWriter + ObsidianWriter
├── ingestion/               # Input adapters — one file per source type
│   ├── __init__.py          # load(): picks the loader by file extension
│   ├── pdf.py               # PDF loader (text layer, page selection)
│   └── text.py              # Plain text loader (.txt, .md)
├── tools/                   # LLM integrations only
│   ├── base.py              # LLMProvider Protocol
│   ├── summarizer.py        # Router — delegates to active provider
│   ├── flashcard_generator.py
│   ├── anthropic_provider.py
│   ├── ollama_provider.py
│   └── mock_provider.py
├── cli/                     # Thin CLI wrapper
│   └── main.py
└── tests/                   # Unit tests — all external calls mocked
```

Dependencies flow downward only: `cli → core → tools`.
See [ARCHITECTURE.md](./ARCHITECTURE.md) for the full decision log and architectural rules.

---

## Requirements

- Python 3.11+
- [Ollama](https://ollama.com) (free, local) **or** an Anthropic API key

---

## Setup

```bash
git clone https://github.com/oCarlosHenriqueB/second-brain-agent.git
cd second-brain-agent

python3 -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate

pip install -r requirements.txt

cp .env.example .env
# Edit .env — set LLM_PROVIDER and credentials
```

The CLI reads `.env` from the project root automatically. Variables exported in the
shell take precedence, so `LLM_PROVIDER=mock python3 -m cli.main ...` still overrides it.

---

## LLM Providers

Select the provider via the `LLM_PROVIDER` environment variable:

| Provider | Value | Requires |
|----------|-------|----------|
| Ollama (default) | `ollama` | [Ollama app](https://ollama.com/download) + `ollama pull llama3.2` |
| Anthropic | `anthropic` | `ANTHROPIC_API_KEY` in `.env` |
| Mock | `mock` | Nothing — for tests and CI |

### Ollama setup (free, local)

```bash
# Install from https://ollama.com/download
ollama pull llama3.2:3b   # ~2GB, recommended (works on 8GB RAM)
# llama3.2:1b (~1.3GB) also runs, but returns fewer cards and repeats ideas
```

---

## Usage

### Standard (outputs to `outputs/`)

```bash
export LLM_PROVIDER=ollama
export OLLAMA_MODEL=llama3.2:3b
python3 -m cli.main --file artigo.txt --topic "RAG"
```

### With Obsidian integration

Set `OBSIDIAN_VAULT_PATH` and the agent saves directly to your vault:

```bash
export OBSIDIAN_VAULT_PATH="/Users/yourname/Documents/MyVault"
export LLM_PROVIDER=ollama
export OLLAMA_MODEL=llama3.2:3b
python3 -m cli.main --file artigo.txt --topic "RAG"
```

Creates in your vault:
```
MyVault/
└── RAG/
    ├── RAG — Resumo.md      ← YAML frontmatter + link to the flashcards
    └── RAG — Flashcards.md  ← YAML frontmatter + link to the summary
```

Each file includes:
```yaml
---
title: "RAG — Resumo"
date: 2026-06-06
tags: ["second-brain", "summary"]
source: "artigo.txt"
---
```

### PDF input

```bash
python3 -m cli.main --file apostila.pdf --topic "Biologia"
python3 -m cli.main --file apostila.pdf --topic "Fotossíntese" --pages 12-18
```

- Reads the PDF's text layer. Scanned PDFs (images only) are reported with a clear error — OCR is not supported yet.
- `--pages` takes 1-based pages: `5`, `1-10`, `1-3,7,10-12`.
- Long texts (over ~2,500 words) are processed in parts with the Ollama provider: the summary gets one section per part and flashcards are spread across parts. Expect a few minutes per part on an 8GB M1.

### Options

| Flag | Description | Default |
|------|-------------|---------|
| `--file`, `-f` | Input file: `.pdf`, `.txt` or `.md` | required |
| `--topic`, `-t` | Label used in output headers | `"Unknown"` |
| `--output-dir`, `-o` | Output directory (FileWriter only) | `outputs/` |
| `--pages`, `-p` | PDF only: pages to read, e.g. `1-10` or `1-3,7` | all pages |

---

## Running tests

```bash
export LLM_PROVIDER=mock
pytest tests/ -v
```

---

## Roadmap

| Version | Scope | Status |
|---------|-------|--------|
| V1 | Text → Summary + Flashcards → Markdown | ✅ Done |
| V2 | Obsidian output adapter | ✅ Done |
| — | **Validation Phase** — daily use with real content | 🔄 In progress |
| V3 | PDF input adapter + long-text processing | ✅ Done |
| V4 | YouTube + web ingestion | Planned |
| V5 | ChromaDB + semantic memory | Planned |

---

## License

MIT — see [LICENSE](./LICENSE)
