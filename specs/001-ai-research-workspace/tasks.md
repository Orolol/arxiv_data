# Tasks: AI Research Workspace

**Input**: Design documents from `/specs/001-ai-research-workspace/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/

**Tests**: Not explicitly requested — test tasks omitted.

**Organization**: Tasks grouped by user story for independent implementation and testing.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story (US1, US2, US3, US4)

---

## Phase 1: Setup

**Purpose**: Project initialization, new dependencies, shared infrastructure scaffolding

- [x] T001 Add new dependencies to pyproject.toml: Jinja2, python-multipart, structlog, htmx (no pip package — served via CDN or static)
- [x] T002 [P] Create directory structure: src/services/, src/ui/, src/ui/templates/, src/ui/static/
- [x] T003 [P] Extend config/settings.py with UI settings (template_dir, static_dir) and observability settings (log_level, log_format)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Database schemas and core infrastructure that ALL user stories depend on

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

- [x] T004 Add Agent table schema and CRUD methods to src/storage/database.py (id, display_name, first_seen_at, last_seen_at, item_count, experiment_count) with auto-create-on-first-use logic
- [x] T005 [P] Add ActivityLog table schema and insert method to src/storage/database.py (id, event_type, agent_id, entity_type, entity_id, details JSON, timestamp) with indexes on event_type, agent_id, timestamp
- [x] T006 [P] Implement src/services/observability.py: configure structlog for JSON output (FR-030), create MetricsCollector class that queries database for pipeline/research room stats (FR-032), create HealthChecker class that probes SQLite, LanceDB, embedding model status (FR-033)
- [x] T007 Add /health endpoint (detailed component status) and /metrics endpoint to src/api/main.py using observability service (FR-032, FR-033)
- [x] T008 [P] Add /activity GET endpoint to src/api/main.py for querying activity log with filters (event_type, agent_id, limit, since) (FR-031)

**Checkpoint**: Foundation ready — agents table, activity log, observability endpoints operational

---

## Phase 3: User Story 1 — Agent Retrieves Research Knowledge (Priority: P1) 🎯 MVP

**Goal**: Complete the knowledge base pipeline and provide agent-friendly query interface with entity filtering and completeness indicators.

**Independent Test**: Query "state-of-the-art on MMLU benchmark" via API/MCP and verify results include relevant papers with extracted metrics, model names, and a completeness indicator.

### Implementation for User Story 1

- [x] T009 [US1] Implement src/services/pipeline_service.py: orchestrate sync→extract→embed as a managed pipeline with progress events, pipeline_id tracking, and structlog logging for each stage (FR-005, FR-030)
- [x] T010 [US1] Add POST /pipeline/run endpoint to src/api/main.py returning pipeline_id and WebSocket URL for progress; add GET /pipeline/{id}/status endpoint (FR-005)
- [x] T011 [US1] Add WebSocket endpoint /ws/pipeline/{pipeline_id} to src/api/main.py that streams pipeline progress events from pipeline_service (FR-025)
- [x] T012 [US1] Enhance POST /search endpoint in src/api/main.py to accept new filter parameters: models, benchmarks, techniques, contribution_type, chunk_level, date_from, date_to (FR-003, FR-007)
- [x] T013 [US1] Extend search_enriched method in src/embedders/embedder.py to support the new combined filters (models + benchmarks + techniques + contribution_type + chunk_level + date range) (FR-007)
- [x] T014 [US1] Add CompletenessIndicator to search responses in src/api/main.py: query database for extraction_pct and embedding_pct, include in every search response (FR-004)
- [x] T015 [US1] Extend GET /stats endpoint in src/api/main.py to include completeness indicator and per-category breakdown (FR-004)
- [x] T016 [US1] Extend MCP server src/mcp/server.py: update existing search tools to pass new filter parameters through to embedder; add completeness indicator to search results (FR-006)
- [x] T017 [US1] Add pipeline MCP tool to src/mcp/server.py: run_pipeline(operations, sync_days, extract_limit, embed_limit) that triggers pipeline_service (FR-006)
- [x] T018 [US1] Log all search and pipeline operations to activity_log via observability service in src/api/main.py and src/mcp/server.py (FR-031)

**Checkpoint**: Knowledge base fully queryable with entity filters, completeness indicators, and managed pipeline. MVP complete.

---

## Phase 4: User Story 2 — Agents Collaborate in Research Room (Priority: P2)

**Goal**: Persistent threaded research room where agents can post ideas, critique, and search semantically.

**Independent Test**: Agent A posts an idea referencing papers, Agent B retrieves it and adds a critique. Both are persisted, threaded, and searchable via semantic query.

### Implementation for User Story 2

- [x] T019 [US2] Add ResearchItem table to src/storage/database.py: schema with materialized path (id, parent_id, path, author_agent_id, item_type, status, title, content, tags JSON, referenced_papers JSON, embedding_status, embedding_id, created_at, updated_at), indexes on path, (status, item_type), author_agent_id, created_at DESC. Add FTS5 virtual table on title+content.
- [x] T020 [P] [US2] Add ResearchItemVector LanceDB table to src/storage/vector_store.py: schema (id, content, item_type, author_agent_id, tags, status, created_at, vector[1024]). Add search_similar_research_items method with filters (item_types, status, limit).
- [x] T021 [US2] Extend src/embedders/embedder.py: add embed_research_item(item_id) and batch_embed_research_items methods that generate embeddings and store in LanceDB research_item_vectors table.
- [x] T022 [US2] Implement src/services/research_service.py: create_item (auto-create agent, build materialized path, embed content, query LanceDB for top-5 similar items, insert into SQLite, log activity, return item + similar suggestions), get_item, get_thread (path LIKE query), list_threads (root items with reply counts), update_item (status/tags), search (semantic via LanceDB + optional FTS5 fallback). (FR-010, FR-011, FR-012, FR-013, FR-014, FR-018)
- [x] T023 [US2] Add research room REST endpoints to src/api/main.py: POST /research/items (create with similar suggestions), GET /research/items (list/filter), GET /research/items/{id} (with optional thread), PATCH /research/items/{id} (update status/tags), POST /research/search (semantic search), GET /research/threads (root threads with reply counts). (FR-010, FR-017)
- [x] T024 [US2] Add research room MCP tools to src/mcp/server.py: create_research_item, search_research_room, get_research_thread, list_research_threads, update_research_item — all delegating to research_service. (FR-017)
- [x] T025 [US2] Log all research room operations (item_created, item_updated, search) to activity_log via observability service (FR-031)

**Checkpoint**: Research room fully functional — agents can post, reply, search, and get similarity suggestions. Threads are browsable.

---

## Phase 5: User Story 3 — Agent Conducts Independent Experiment (Priority: P3)

**Goal**: Structured experiment lifecycle with state machine, audit trail, and auto-generated result items.

**Independent Test**: Create experiment from proposal, claim it, start it, complete it with results. Verify state transitions are logged and result item is auto-created in research room.

**Depends on**: Phase 4 (US2) — experiments link to research items

### Implementation for User Story 3

- [x] T026 [US3] Add Experiment and ExperimentStateLog tables to src/storage/database.py: Experiment (id, proposal_item_id, result_item_id, state, claimed_by_agent_id, hypothesis, methodology, config JSON, results_data JSON, conclusions, timestamps), ExperimentStateLog (id, experiment_id, from_state, to_state, agent_id, metadata JSON, timestamp). Indexes on state, claimed_by_agent_id, proposal_item_id.
- [x] T027 [US3] Implement src/services/experiment_service.py: create_experiment (from proposal item), claim (validate state=proposed, set claimed), start (validate state=claimed by same agent), complete (validate state=in_progress, store results, auto-create result research_item via research_service, log state transition), fail (store error, log), release_claim (back to proposed), list_experiments (with filters), get_experiment_with_history. State machine enforced in each transition method. (FR-015, FR-016)
- [x] T028 [US3] Add experiment REST endpoints to src/api/main.py: POST /research/experiments (create), GET /research/experiments (list with filters), GET /research/experiments/{id} (detail with state history), POST .../claim, POST .../start, POST .../complete, POST .../fail. (FR-016, FR-017)
- [x] T029 [US3] Add experiment MCP tools to src/mcp/server.py: create_experiment, claim_experiment, start_experiment, complete_experiment, fail_experiment, list_experiments, get_experiment_details — all delegating to experiment_service. (FR-017)
- [x] T030 [US3] Log all experiment state transitions to activity_log via observability service (FR-031)

**Checkpoint**: Full experiment lifecycle works. Agents can propose, claim, execute, and report experiments with audit trail.

---

## Phase 6: User Story 4 — Human Pilots the Workspace via UI (Priority: P4)

**Goal**: Web dashboard for human oversight — browse KB, view research threads, trigger pipelines, steer research.

**Independent Test**: Open browser to localhost:8000, see dashboard with KB stats, browse a research thread, trigger a pipeline sync.

**Depends on**: Phase 3 (US1) for pipeline/KB views, Phase 4 (US2) for research threads, Phase 5 (US3) for experiment views

### Implementation for User Story 4

- [x] T031 [US4] Create src/ui/routes.py: FastAPI router with Jinja2 template rendering, mount static files. Register router in src/api/main.py.
- [x] T032 [US4] Create src/ui/templates/base.html: base layout with navigation (Dashboard, Knowledge Base, Research Room, Experiments, Pipeline), HTMX script include via CDN, minimal CSS link.
- [x] T033 [P] [US4] Create src/ui/static/styles.css: minimal CSS for information-dense layout (tables, cards, thread indentation, status badges, responsive grid).
- [x] T034 [US4] Create src/ui/templates/dashboard.html: main dashboard showing KB stats (papers count, extraction/embedding progress bar), recent research room activity (last 10 items), active experiments summary, pipeline status. Use HTMX hx-get for auto-refresh. (FR-021)
- [x] T035 [P] [US4] Create src/ui/templates/kb/search.html: search form with filters (query, categories, date range, techniques, models, benchmarks), results table with paper title, score, entities, contribution type. HTMX form submission. (FR-022)
- [x] T036 [P] [US4] Create src/ui/templates/kb/paper.html: paper detail view with metadata, abstract, chunks by level, extracted entities. (FR-022)
- [x] T037 [P] [US4] Create src/ui/templates/research/threads.html: list of root threads with reply count, last activity, type badges. Sortable by recent/active. (FR-023)
- [x] T038 [US4] Create src/ui/templates/research/thread.html: thread detail with indented replies (using path depth), author agent, timestamps, referenced papers as links, reply form. HTMX for posting replies. (FR-023)
- [x] T039 [P] [US4] Create src/ui/templates/research/new.html: form to create research directive (item_type=directive) with title, content, tags, paper references. (FR-024)
- [x] T040 [P] [US4] Create src/ui/templates/experiments/list.html: experiment table with state, claimed agent, proposal link, timestamps. Filterable by state. (FR-026)
- [x] T041 [US4] Create src/ui/templates/experiments/detail.html: experiment detail with state history timeline, hypothesis, methodology, results data table/chart, conclusions. (FR-026)
- [x] T042 [US4] Create src/ui/templates/pipeline/status.html: pipeline control panel — buttons to trigger sync/extract/embed, active pipeline progress via HTMX WebSocket polling, operation history. (FR-025)
- [x] T043 [US4] Add UI route handlers in src/ui/routes.py: GET / (dashboard), GET /kb/search, GET /kb/paper/{id}, GET /research/threads (list), GET /research/threads/{id} (detail), GET /research/new, POST /research/new, GET /experiments (list), GET /experiments/{id} (detail), GET /pipeline (status), POST /pipeline/trigger. All rendering Jinja2 templates with data from services.

**Checkpoint**: Full pilot UI operational. Humans can monitor, browse, search, and steer the workspace.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Final integration, hardening, and validation

- [x] T044 Add concurrent read/write handling: ensure SQLite WAL mode is enabled in src/storage/database.py for safe concurrent access during pipeline runs (edge case from spec)
- [x] T045 Add experiment timeout detection: background task in src/services/experiment_service.py that marks experiments as failed if in_progress for >24h without update (edge case from spec)
- [x] T046 Validate end-to-end: run full pipeline (sync small batch → extract → embed), create research item via API, create experiment, complete experiment, verify all data flows through to UI
- [x] T047 Run quickstart.md validation: execute each command from quickstart.md and verify expected behavior

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: No dependencies — start immediately
- **Phase 2 (Foundational)**: Depends on Phase 1
- **Phase 3 (US1 - KB)**: Depends on Phase 2 — can start immediately after
- **Phase 4 (US2 - Research Room)**: Depends on Phase 2 — can run in parallel with US1
- **Phase 5 (US3 - Experiments)**: Depends on Phase 4 (US2) — experiments link to research items
- **Phase 6 (US4 - UI)**: Depends on Phases 3, 4, 5 — needs all backend services
- **Phase 7 (Polish)**: Depends on all prior phases

### User Story Dependencies

- **US1 (KB)**: Independent after Phase 2
- **US2 (Research Room)**: Independent after Phase 2 (can parallel with US1)
- **US3 (Experiments)**: Requires US2 (research items exist)
- **US4 (UI)**: Requires US1 + US2 + US3 (renders all data)

### Parallel Opportunities

**Within Phase 2**: T005, T006 can run in parallel with T004
**US1 + US2 in parallel**: After Phase 2, US1 (T009-T018) and US2 (T019-T025) can be worked simultaneously
**Within US4**: T033, T035, T036, T037, T039, T040 can all run in parallel (independent templates)

---

## Parallel Example: User Story 2

```bash
# These can run in parallel (different files):
Task: "T020 Add ResearchItemVector LanceDB table to src/storage/vector_store.py"
# runs alongside T019 (SQLite schema in database.py)

# Within US4, these template tasks can all run in parallel:
Task: "T035 Create src/ui/templates/kb/search.html"
Task: "T036 Create src/ui/templates/kb/paper.html"
Task: "T037 Create src/ui/templates/research/threads.html"
Task: "T039 Create src/ui/templates/research/new.html"
Task: "T040 Create src/ui/templates/experiments/list.html"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup
2. Complete Phase 2: Foundational
3. Complete Phase 3: User Story 1 (KB completion + enhanced queries)
4. **STOP and VALIDATE**: Search via API/MCP, verify completeness indicators, run pipeline
5. Deploy/demo if ready

### Incremental Delivery

1. Setup + Foundational → Infrastructure ready
2. US1 (KB) → Agents can query knowledge base with full filters → **MVP**
3. US2 (Research Room) → Agents can collaborate → Demo
4. US3 (Experiments) → Agents can run structured experiments → Demo
5. US4 (UI) → Human oversight and steering → Full product
6. Polish → Production-ready

### Parallel Team Strategy

With 2 agents/developers after Phase 2:
- Agent A: US1 (KB pipeline + queries)
- Agent B: US2 (Research room)
- Then: US3 (experiments, needs US2)
- Then: US4 (UI, needs all)

---

## Notes

- [P] tasks = different files, no dependencies
- [Story] label maps task to specific user story
- Existing code in src/api/main.py, src/mcp/server.py, src/storage/*.py, src/embedders/embedder.py is EXTENDED, not rewritten
- Commit after each task or logical group
- Stop at any checkpoint to validate story independently
