# Implementation Plan: AI Research Workspace

**Branch**: `001-ai-research-workspace` | **Date**: 2026-01-31 | **Spec**: [spec.md](./spec.md)
**Input**: Feature specification from `/specs/001-ai-research-workspace/spec.md`

## Summary

Build a complete AI/LLM research workspace for autonomous agents in 4 parts: (1) complete the existing arXiv knowledge base pipeline and enhance query capabilities with entity filtering and completeness indicators, (2) build a persistent research room where agents can share ideas, critique, and collaborate via threaded discussions with semantic search, (3) add experiment lifecycle tracking (propose → claim → execute → report), and (4) build a pilot web UI using HTMX for human oversight and steering. All capabilities exposed via REST API and MCP server.

## Technical Context

**Language/Version**: Python >=3.10
**Primary Dependencies**: FastAPI, LanceDB, sentence-transformers (Qwen3-Embedding-0.6B), Docling, Typer, Rich, Jinja2, HTMX, structlog
**Storage**: SQLite (metadata + research room + activity log) + LanceDB (vector embeddings)
**Testing**: pytest
**Target Platform**: Linux server (single machine with GPU)
**Project Type**: Web application (server-rendered with HTMX)
**Performance Goals**: <5s search response, 50 concurrent agent interactions
**Constraints**: Single machine, ~40GB disk, GPU required for extraction/embedding
**Scale/Scope**: ~10k papers, hundreds of research items, <10 concurrent agents

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

Constitution is not yet filled in (template only). No gates to enforce. Proceed.

**Post-Phase 1 re-check**: No violations. Design follows existing project patterns (SQLite + LanceDB, FastAPI, MCP).

## Project Structure

### Documentation (this feature)

```text
specs/001-ai-research-workspace/
├── plan.md              # This file
├── research.md          # Phase 0: technology decisions
├── data-model.md        # Phase 1: entity definitions and schemas
├── quickstart.md        # Phase 1: setup and usage guide
├── contracts/
│   ├── api-contracts.yaml   # OpenAPI 3.1 specification
│   └── mcp-tools.md        # MCP tool contracts
├── checklists/
│   └── requirements.md     # Spec quality checklist
└── tasks.md             # Phase 2 output (created by /speckit.tasks)
```

### Source Code (repository root)

```text
src/
├── api/
│   └── main.py              # Extended with research room + experiment + observability endpoints
├── mcp/
│   └── server.py            # Extended with research room + experiment MCP tools
├── cli.py                   # Extended with research room CLI commands
├── collectors/
│   └── arxiv_fetcher.py     # Existing (no changes expected)
├── extractors/
│   ├── pdf_extractor.py     # Existing (no changes expected)
│   └── entity_extractor.py  # Existing (no changes expected)
├── embedders/
│   └── embedder.py          # Extended to handle research item embeddings
├── storage/
│   ├── database.py          # Extended with research_items, experiments, agents, activity_log tables
│   └── vector_store.py      # Extended with research_item_vectors LanceDB table
├── services/                # NEW: business logic layer
│   ├── research_service.py  # Research room CRUD, threading, similarity suggestions
│   ├── experiment_service.py # Experiment lifecycle state machine
│   ├── pipeline_service.py  # Pipeline orchestration with progress events
│   └── observability.py     # Structured logging, metrics, health checks
└── ui/                      # NEW: server-rendered UI
    ├── routes.py            # FastAPI routes for HTML pages
    ├── templates/
    │   ├── base.html        # Layout with navigation
    │   ├── dashboard.html   # Main dashboard (KB stats, activity, experiments)
    │   ├── kb/
    │   │   ├── search.html  # Paper search interface
    │   │   └── paper.html   # Paper detail view
    │   ├── research/
    │   │   ├── threads.html # Thread listing
    │   │   ├── thread.html  # Thread detail with replies
    │   │   └── new.html     # Create research item form
    │   ├── experiments/
    │   │   ├── list.html    # Experiment listing
    │   │   └── detail.html  # Experiment detail with state history
    │   └── pipeline/
    │       └── status.html  # Pipeline control and progress
    └── static/
        └── styles.css       # Minimal CSS

config/
└── settings.py              # Extended with UI and observability settings
```

**Structure Decision**: Extending the existing single-project structure. Adding `src/services/` for business logic (keeping API routes thin) and `src/ui/` for server-rendered templates. No separate frontend project — HTMX handles interactivity server-side.

## Complexity Tracking

No constitution violations to justify.
