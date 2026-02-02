# Implementation Plan: Knowledge Graph Pipeline

**Branch**: `002-knowledge-graph-pipeline` | **Date**: 2026-01-31 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/002-knowledge-graph-pipeline/spec.md`

## Summary

Transform the flat chunk-based extraction pipeline into a Knowledge Graph system. Papers are analyzed by an LLM to extract structured knowledge (claims, methods, results, relations, limitations, future directions), stored as typed nodes and edges in a graph. Nodes are clustered into research sub-domains with LLM-generated summaries. A gap detector identifies unexplored combinations, scaling gaps, contradictions, and stale directions. Agent-facing tools provide 3-level navigation: cluster overviews → graph traversal → evidence chunks.

## Technical Context

**Language/Version**: Python 3.12
**Primary Dependencies**: FastAPI, FastMCP, structlog, LanceDB, sentence-transformers, litellm, instructor, scikit-learn
**Storage**: SQLite (WAL mode) + LanceDB (vector store) — both existing
**Testing**: Manual validation + syntax checks (no test framework per project conventions)
**Target Platform**: Linux server
**Project Type**: Single Python project with API + MCP server
**Performance Goals**: 50 papers/hour (API), 10 papers/hour (local 3B); graph traversal < 2s for 100K nodes
**Constraints**: LLM cost proportional to paper count; existing search tools unchanged
**Scale/Scope**: ~9,500 existing papers to reprocess; ~50-200 new papers/week

## Constitution Check

*GATE: No project-specific constitution defined. Using default engineering best practices.*

No violations. Proceeding.

## Project Structure

### Documentation (this feature)

```text
specs/002-knowledge-graph-pipeline/
├── plan.md              # This file
├── research.md          # Phase 0: technology decisions
├── data-model.md        # Phase 1: KG data model
├── quickstart.md        # Phase 1: usage guide
└── contracts/
    ├── api-contracts.yaml   # OpenAPI for KG endpoints
    └── mcp-tools.md         # MCP tool definitions
```

### Source Code (repository root)

```text
src/
├── models/
│   └── kg_models.py          # NEW: KG dataclasses + pydantic models
├── extractors/
│   ├── pdf_extractor.py      # EXISTING (unchanged)
│   ├── entity_extractor.py   # EXISTING (unchanged)
│   └── knowledge_extractor.py # NEW: LLM-based structured extraction
├── services/
│   ├── llm_provider.py       # NEW: LLM abstraction (local + API)
│   ├── kg_service.py         # NEW: graph building + dedup + traversal
│   ├── cluster_service.py    # NEW: clustering + summaries
│   ├── gap_detector.py       # NEW: research gap detection
│   ├── pipeline_service.py   # MODIFY: add kg_extract + cluster ops
│   ├── research_service.py   # EXISTING (unchanged)
│   ├── experiment_service.py # EXISTING (unchanged)
│   └── observability.py      # EXISTING (unchanged)
├── storage/
│   ├── database.py           # MODIFY: add KG tables + CRUD + traversal
│   └── vector_store.py       # MODIFY: add KG vector tables
├── api/
│   └── main.py               # MODIFY: add /kg/ endpoints
├── mcp/
│   └── server.py             # MODIFY: add KG tools
└── embedders/
    └── embedder.py           # EXISTING (unchanged)

scripts/
└── reprocess_kg.py           # NEW: batch reprocessing script

config/
└── settings.py               # MODIFY: add LLM provider settings
```

**Structure Decision**: Follows existing project layout. New files in existing directories (src/models/, src/services/, src/extractors/). One new script in scripts/.
