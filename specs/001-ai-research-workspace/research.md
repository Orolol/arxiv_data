# Research: AI Research Workspace

**Date**: 2026-01-31
**Feature**: 001-ai-research-workspace

## R1: UI Framework for Pilot Dashboard

**Decision**: FastAPI + Jinja2 + HTMX

**Rationale**:
- Backend is already FastAPI — no context switching, single Python codebase
- HTMX provides real-time updates via WebSocket extension (`hx-ws`) and SSE for pipeline progress without a JavaScript build toolchain
- Server-side rendering with Jinja2 partials handles information-dense dashboards well
- Small team maintainability: no separate frontend build, no JS state management
- Sufficient for threaded discussions, search, tables, and charts

**Alternatives considered**:
- React/Vue SPA: Overkill — two codebases, duplicate logic, higher maintenance burden for a pilot
- Streamlit/Gradio: Architectural mismatch — full-app reruns, limited layout control, not designed for production multi-view apps
- FastHTML: Too immature, smaller ecosystem

## R2: Threaded Discussion Storage Pattern

**Decision**: Hybrid materialized path + adjacency list in SQLite

**Rationale**:
- `parent_id` (adjacency list) for direct parent link and simple inserts
- `path` column (materialized path like `root_id/child_id/grandchild_id`) for O(1) subtree queries via `WHERE path LIKE 'root_id/%'`
- Avoids recursive CTEs for thread retrieval — single indexed query
- Consistent with existing SQLite usage patterns in the project

**Alternatives considered**:
- Pure adjacency list: Requires recursive CTEs for subtree, slower for deep threads
- Nested sets: Complex on insert/update, overkill for discussion trees
- Closure table: Extra join table, unnecessary complexity at this scale

## R3: Experiment Lifecycle Tracking

**Decision**: State machine enforced in application logic + audit log table

**Rationale**:
- `experiments` table with `state` column: proposed → claimed → in_progress → completed/failed
- `experiment_state_log` table for audit trail (from_state, to_state, agent_id, timestamp, metadata)
- State transitions validated in Python service layer, not database constraints
- Supports recovery: failed experiments can be re-claimed

**Alternatives considered**:
- Database-level constraints: Too rigid, harder to extend states later
- Event sourcing: Overkill for expected volume (hundreds of experiments)

## R4: Similar Items Suggestion on Create

**Decision**: Synchronous embedding + pre-insert LanceDB search, return top-5 similar

**Rationale**:
- Generate embedding for new content immediately on create
- Query LanceDB for similar existing items BEFORE persisting
- Return similar items in the create response (non-blocking suggestion)
- Then persist the new item and its embedding
- Reuses existing Qwen3-Embedding-0.6B model and LanceDB infrastructure

**Alternatives considered**:
- Async-only embedding: Would miss the "suggest on create" use case
- Separate dedup service: Unnecessary infrastructure for this scale

## R5: Observability Stack

**Decision**: Python `structlog` for JSON logging + FastAPI endpoints for metrics/health

**Rationale**:
- `structlog` integrates naturally with Python/FastAPI, produces JSON logs
- Metrics endpoint: simple JSON response from FastAPI (no Prometheus needed for pilot)
- Health check: component-level status (SQLite, LanceDB, embedding model, pipeline worker)
- Agent activity log stored in SQLite for queryability via API

**Alternatives considered**:
- Prometheus + Grafana: Too heavy for single-machine pilot
- OpenTelemetry: Good but adds complexity; can migrate later if needed
