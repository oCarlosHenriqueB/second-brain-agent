# Architecture — Second Brain Agent

## Overview

Second Brain Agent transforms consumed content (text, PDFs, videos, web pages)
into structured knowledge through summaries, flashcards, and semantic memory.

The architecture prioritizes simplicity and extensibility: each version adds a
new adapter without modifying existing business logic.

---

## Directory Structure

```
second-brain-agent/
├── core/           # Business logic — no LLM SDKs, no interface dependencies
│   ├── models.py   # Domain models: Summary, FlashcardDeck, ProcessResult
│   ├── pipeline.py # Orchestration: text → ProcessResult
│   └── writer.py   # Output adapter interface + FileWriter + ObsidianWriter
├── ingestion/      # Input adapters — one file per source type
│   ├── __init__.py # load(): routes by file extension
│   ├── pdf.py      # PDF loader
│   └── text.py     # Plain text loader
├── tools/                    # LLM integrations only — no business logic
│   ├── base.py               # LLMProvider Protocol (SummarizeProvider, FlashcardProvider)
│   ├── summarizer.py         # Router: delegates to active provider
│   ├── flashcard_generator.py# Router: delegates to active provider
│   ├── anthropic_provider.py # Anthropic Claude implementation
│   ├── ollama_provider.py    # Ollama local implementation (default)
│   └── mock_provider.py      # Mock implementation for tests and CI
├── cli/            # Thin CLI wrapper — argument parsing only
│   └── main.py
└── tests/          # Unit tests — all external calls are mocked
```

---

## Dependency Flow

```
cli/  ──►  core/pipeline  ──►  tools/
                │
                ├──►  core/models
                └──►  core/writer (BaseWriter)
                            └──►  FileWriter
                                  ObsidianWriter (IA/raw + IA/wiki)

ingestion/  ──►  cli/  (text loaded before pipeline is called)
```

**Rule: dependencies flow downward only.**
`core/` and `tools/` never import from `cli/`, `api/`, or any interface layer.

---

## Architectural Rules

### Rule 1 — `tools/` is restricted to LLM integrations
`tools/` contains only modules that call language model APIs.
It must not become a generic utilities folder.
Non-LLM utilities belong in `core/` or a dedicated `utils/` module.

### Rule 2 — No premature abstractions
Abstractions are introduced only when there is a concrete second use case.
`BaseWriter` exists because `FileWriter` and `ObsidianWriter` share the same
interface. A `BaseIngestion` class will only be created when a second loader
is implemented.

### Rule 3 — `pipeline.py` has no knowledge of storage
The pipeline receives a `writer: BaseWriter` via dependency injection.
It calls `writer.write(result)` and stops there.
It never opens files, imports `pathlib`, or knows where data is persisted.

### Rule 4 — Architectural decisions are documented here
This file is updated whenever a significant decision is made.
It documents the motivation, the alternatives considered, and the trade-offs
accepted — not just the outcome.

### Rule 5 — `core/` never imports LLM SDKs
`anthropic`, `openai`, `ollama`, and any other model provider SDK must remain
isolated in `tools/`.
Motivation: decouples business logic from infrastructure, simplifies testing,
and allows swapping providers without touching the pipeline.

**Implementation:** `tools/summarizer.py` and `tools/flashcard_generator.py` act
as routers — they read `LLM_PROVIDER` from the environment and delegate to the
correct provider module. `core/pipeline.py` is unaware of this routing.

**Provider selection:**
```
LLM_PROVIDER=ollama     → tools/ollama_provider.py     (default, free, local)
LLM_PROVIDER=anthropic  → tools/anthropic_provider.py  (requires API key)
LLM_PROVIDER=mock       → tools/mock_provider.py       (tests and CI)
```

**Contract:** `tools/base.py` defines two `Protocol` classes —
`SummarizeProvider` and `FlashcardProvider` — that document the expected
interface. Providers satisfy the contract structurally (duck typing);
no inheritance is required. The Protocol uses `core.models.Flashcard`
as the shared return type, avoiding circular imports between `tools/` modules.

---

## Versioning Roadmap

| Version | Scope | Status |
|---------|-------|--------|
| V1 | MVP: text → summary + flashcards → Markdown files | ✅ Done |
| V2 | `ObsidianWriter` — save outputs directly to Obsidian vault | ✅ Done |
| — | Validation phase — daily use with real content | 🔄 In progress |
| V3 | `ingestion/pdf.py` — PDF as input source | ✅ Done |
| V4 | `ingestion/youtube.py`, `ingestion/web.py` | Planned |
| V5 | ChromaDB + semantic memory + connections between notes | Planned |

Each version adds a new adapter. The pipeline is never rewritten.

---

## Decisions Log

### 2026-06 — Initial architecture
**Decision:** separate `core/`, `tools/`, `ingestion/`, and `cli/` from the start.
**Alternatives considered:** flat structure (all modules in root), single `agent.py` file.
**Reason rejected:** flat structure couples orchestration to interface; harder to test
and impossible to reuse across CLI, API, and bot without refactoring.

### 2026-06 — ObsidianWriter before PDF
**Decision:** implement Obsidian integration (V2) before PDF ingestion (V3).
**Reason:** the first user already uses Obsidian daily. Obsidian forces the creation
of the `BaseWriter` abstraction, which PDF and all future output adapters will reuse.

### 2026-06 — No LLMProvider abstraction in V1 (superseded)
**Original decision:** call the Anthropic SDK directly, no abstract interface.
**Reason at the time:** only one provider; Rule #2 applies.
**Superseded by:** 2026-06 provider routing decision below.

### 2026-06 — Provider routing via LLM_PROVIDER + Protocol
**Context:** API credits unavailable; need to run locally without cost.
**Decision:** introduce `tools/base.py` with `SummarizeProvider` and
`FlashcardProvider` Protocols. Refactor `tools/summarizer.py` and
`tools/flashcard_generator.py` into routers. Add `OllamaProvider` (default),
`AnthropicProvider`, and `MockProvider`.
**Why Protocol and not ABC:** providers don't need to inherit from a base class.
Structural typing (duck typing) is sufficient and more idiomatic in Python 3.10+.
**Why now and not premature:** three concrete providers were being implemented
simultaneously. Defining the contract at this point costs 15 lines and prevents
interface drift across providers. Rule #2 is satisfied — the need is concrete.
**Circular import resolution:** `tools/base.py` imports `Flashcard` from
`core/models.py` (neutral location), not from `tools/flashcard_generator.py`.
This eliminates any risk of circular imports within `tools/`.
**Impact on pipeline:** zero. `core/pipeline.py` was not modified.

### 2026-11 — ObsidianWriter selected by environment, not by flag
**Decision:** `cli/main.py` picks `ObsidianWriter` when `OBSIDIAN_VAULT_PATH` is set,
`FileWriter` otherwise. No new CLI flag.
**Reason:** the vault path is a per-machine setting, not a per-run choice; it lives
in `.env` next to `LLM_PROVIDER`. The pipeline is unchanged (Rule #3).
**Safety:** the topic is turned into a single folder name (characters such as `/`,
`:`, `?`, `#` are replaced by `-`), so a topic can never create nested folders or
write outside the vault. Frontmatter strings are JSON-quoted, which is valid YAML
and survives quotes in topics or file names.

### 2026-11 — Ollama prompts tuned for small local models
**Context:** first real run with `llama3.2:1b` on a 111-word Portuguese text gave a
one-sentence summary and 1–6 flashcards in English, with factual slips.
The parser was fine; the model ignored "match the input language" and the requested count.
**Decision:** inside `tools/ollama_provider.py` only — detect the language and write the
prompt in it, request flashcards as JSON (Ollama `format` schema), lower the temperature,
retry for missing cards, size cards and summary bullets to the text length, and
recommend `llama3.2:3b`.
**Why not in `core/`:** prompt and retry policy are provider details (Rule #5);
the pipeline and other providers are unchanged.
**Result (same text, 3B):** 3 bullets covering the whole text, 5 distinct cards in Portuguese.

### 2026-11 — Obsidian note names include the topic
**Context:** first run in a real vault. Every topic produced `summary.md` and
`flashcards.md`, so the quick switcher, search and `[[links]]` would list many
identical names.
**Decision:** `ObsidianWriter` writes `{topic} — Resumo.md` and `{topic} — Flashcards.md`
and adds a `[[link]]` from each note to the other. `FileWriter` keeps `summary.md` /
`flashcards.md`. Writers expose `summary_path` / `flashcards_path` so the CLI prints
the real destination without knowing the naming rule.

### 2026-11 — PDF ingestion: routing function, not a BaseIngestion class
**Context:** V3 adds the second loader (`ingestion/pdf.py`). Rule #2 said a
`BaseIngestion` abstraction would only appear with a second loader.
**Decision:** no class. Loaders stay plain functions with the same shape
(`load(path, ...) -> str`), and `ingestion.load()` picks one by file extension
(`.pdf` → `pdf.load`, anything else → `text.load`).
**Why:** loaders hold no state and share no behaviour beyond the signature; a
dispatch function gives the CLI a single entry point at a fraction of the code.
Revisit when a loader needs configuration or a non-file source (V4: YouTube, web).
**Details:** text comes from the PDF text layer via `pypdf`; hyphenated line breaks
are joined and bare page-number lines dropped. Scanned PDFs raise a clear error
(OCR out of scope). `--pages` uses 1-based ranges (`1-3,7`).

### 2026-11 — Long texts are processed in parts inside the Ollama provider
**Context:** PDFs easily exceed the 8k-token context of a local model.
**Decision:** `tools/ollama_provider.py` splits texts over `OLLAMA_CHUNK_WORDS`
(default 2,500 ≈ 4k tokens) on paragraph boundaries. The summary gets one section
per part; the flashcard target is shared across parts in proportion to their size,
and earlier questions are passed along to avoid repeats.
**Why per-part sections instead of a final "summary of summaries":** it keeps the
details of every part, costs one LLM call less, and a merge step with a 3B model
tended to drop content.
**Why in the provider:** the context limit belongs to the model. The pipeline and
the Anthropic provider (200k context) are unchanged (Rule #5).
**Trade-off:** a cut in the middle of a topic can confuse the model about that
part; paragraph boundaries reduce but don't remove it.

### 2026-11 — AI area in the vault: raw/ + wiki/, review status
**Context:** five reference videos on "second brain + AI" agreed on one point and
disagreed on another. Agreed: keep sources (`raw/`) apart from what the AI writes
(`wiki/`), Karpathy-style. Disagreed: whether the AI should write your notes at all.
The strongest argument: AI-written summaries in your own notes create a false sense
of learning — the processing step has to be yours.
**Decision:** `ObsidianWriter` writes only inside `{vault}/IA/` (`OBSIDIAN_AI_FOLDER`).
Originals are copied to `IA/raw/` and never edited. Notes carry `autor: ia` and
`status: a-revisar`; the summary has an **O que eu entendi** section that the agent
never overwrites. Reprocessing refreshes the AI text and resets the status.
**Navigation without an LLM:** `Índice.md` (rebuilt every run, so never stale) and
`Fila de revisão.base` (an Obsidian Base filtered by status — created once, since the
user may customise its views). Both are deterministic, instant and free.
**Why not a separate vault:** links between the user's notes and the AI's wiki only
work inside one vault; a folder boundary is enough.
**Trade-off:** notes created before this change stay at the vault root and must be moved.

### 2026-11 — Flashcards from small windows, repeats filtered by word overlap
**Context:** a 4,562-word transcript gave 5–9 of the 12 target cards. Logging each call
showed the 3B model, given a 2,400-word part, kept returning the same generic questions
("O que é o Obsidian?") even when told which ones already existed; each retry cost ~70s.
Exact-match de-duplication let rephrasings through.
**Decision:** flashcards are generated per ~700-word window, each asking for its share
plus one; a shortfall carries over to the next window instead of retrying. Questions
and summary bullets are compared by Jaccard similarity of their content words (stop
words removed, words cut to 6 letters as a cheap stem): ≥ 0.6 for questions, ≥ 0.7 for
bullets counts as a repeat.
**Why not more retries or a bigger model:** retries returned the same answers, and the
machine (8GB) can't run a larger model comfortably. Smaller windows cost the same
prompt tokens in total and steer the model to details it used to skip.
**Summary parts stay at 2,500 words:** the summary needs the wider view; only its
repeated bullets are filtered.

### 2026-11 — Inbox: "processed" is derived from the notes, not stored
**Decision:** `--inbox` processes files in `IA/raw/` that no summary links to via its
`original:` frontmatter. No state file, no "processed" folder.
**Why:** the notes are already the record. Deleting a topic's notes makes its source
pending again; a failed file simply stays pending. Nothing can drift out of sync.
**Topic naming:** Markdown `title` frontmatter first (Obsidian Web Clipper sets it),
then the file name. The Web Clipper replaces a dedicated web loader for now (V4):
point its save location at `IA/raw`.
**Lesson from testing:** the "contained question" de-dup rule (2+ words) looked right on
one transcript and wiped out cards on another, where every question mentions the topic.
It now needs 3+ content words; a rare repeat is cheaper than a lost card.

