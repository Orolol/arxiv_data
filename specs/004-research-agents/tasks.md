# Tasks: Autonomous Research Agents

**Input**: Design documents from `/specs/004-research-agents/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/

**Tests**: Not requested — no test tasks included.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., US1, US2, US3)
- Include exact file paths in descriptions

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project initialization — new files and directories

- [x] T001 Create Pydantic agent decision models (AgentRunConfig, ObservationPlan, ResearchInsight, ExperimentDesign, ExperimentResult, ProgressEvaluation, RunSummary) in src/models/agent_models.py

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Database schema and agent service CRUD that ALL user stories depend on

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

- [x] T002 Add agent_runs and agent_run_log tables to Database._create_tables() in src/storage/database.py — include all fields and indexes from data-model.md
- [x] T003 Add CRUD methods to Database: insert_agent_run, update_agent_run, get_agent_run, list_agent_runs, insert_agent_run_log, get_agent_run_logs in src/storage/database.py
- [x] T004 Implement AgentService class (create_run, get_run, list_runs, update_run_status, log_step, stop_run) in src/services/agent_service.py

**Checkpoint**: Foundation ready — agent run CRUD works, schema in place

---

## Phase 3: User Story 1 — Agent Autonomously Explores a Research Topic (Priority: P1) 🎯 MVP

**Goal**: An agent receives a directive, autonomously queries KB, reads papers, posts ideas/critiques to the research room, identifies gaps — all within a step/token budget.

**Independent Test**: Issue a directive with `--step-budget 5`, verify agent produces ≥3 research items referencing real papers, all threaded under the directive.

### Implementation for User Story 1

- [x] T005 [US1] Implement AgentLoop class skeleton in src/services/agent_loop.py — constructor taking db, research_service, experiment_service, kg_service, llm_provider, agent_service; run(run_id) method with budget checks and graceful stop flag
- [x] T006 [US1] Implement OBSERVE phase in src/services/agent_loop.py — LLM generates ObservationPlan, execute KB searches via ResearchService.search() and KG exploration via KGService; log step
- [x] T007 [US1] Implement THINK phase in src/services/agent_loop.py — LLM generates ResearchInsight(s) from observations, with referenced_papers and related_items; check similarity via ResearchService.create_item() similar_items before posting
- [x] T008 [US1] Implement EVALUATE phase in src/services/agent_loop.py — LLM generates ProgressEvaluation (continue/pivot/stop), enforce step+token budgets at loop top
- [x] T009 [US1] Implement run completion in src/services/agent_loop.py — generate RunSummary via LLM, post as research item threaded under directive, update run status to completed
- [x] T010 [US1] Implement token tracking in src/services/agent_loop.py — extract usage.total_tokens from litellm response metadata after each LLM call, accumulate in AgentRun.tokens_used
- [x] T011 [US1] Implement error handling and graceful degradation in src/services/agent_loop.py — catch exceptions per step, log and continue; fail run only on unrecoverable errors; handle embedding service unavailability

**Checkpoint**: Core agent loop works end-to-end — agent explores a topic autonomously within budget

---

## Phase 4: User Story 2 — Agent Designs and Runs an Experiment (Priority: P2)

**Goal**: After exploring a topic and posting a proposal, agent claims the experiment, executes it, and posts structured results back.

**Independent Test**: Create a proposal manually, run agent, verify experiment transitions through proposed → claimed → in_progress → completed with results.

### Implementation for User Story 2

- [x] T012 [US2] Implement ACT phase — experiment path in src/services/agent_loop.py — when ResearchInsight is a proposal, LLM generates ExperimentDesign; create experiment via ExperimentService, claim it, execute (gather data, compute metrics), post ExperimentResult as threaded research item
- [x] T013 [US2] Handle experiment failure in src/services/agent_loop.py — if execution fails (insufficient data, errors), mark experiment as failed with meaningful error description via ExperimentService

**Checkpoint**: Agent can both explore AND run experiments end-to-end

---

## Phase 5: User Story 3 — Multiple Agents Collaborate (Priority: P2)

**Goal**: Multiple agents on related topics read each other's work, post critiques, avoid duplicates via similarity dedup.

**Independent Test**: Run 2 agents on overlapping topics, verify they reference each other's items and produce <20% near-duplicates.

### Implementation for User Story 3

- [x] T014 [US3] Implement cross-agent awareness in OBSERVE phase of src/services/agent_loop.py — include other agents' recent research items in observation context; read threads from related directives
- [x] T015 [US3] Implement similarity-based dedup in ACT phase of src/services/agent_loop.py — when similarity > threshold (default 0.85), reference existing item instead of posting duplicate; log dedup decisions

**Checkpoint**: Multiple agents can run concurrently without duplicating work

---

## Phase 6: User Story 4 — Human Monitors and Steers Agent Research (Priority: P3)

**Goal**: Human operators monitor and steer agents via API, CLI, and MCP tools.

**Independent Test**: Start agent via CLI, check status via API, stop via MCP; verify all interfaces work.

### Implementation for User Story 4

- [x] T016 [P] [US4] Add 4 REST endpoints to src/api/main.py — POST /agents/runs (start run + launch asyncio task), GET /agents/runs (list with filters), GET /agents/runs/{run_id} (detail + step log), POST /agents/runs/{run_id}/stop
- [x] T017 [P] [US4] Add 4 MCP tools to src/mcp/server.py — start_agent_run, stop_agent_run, get_agent_run_status, list_agent_runs per contracts/api-endpoints.md
- [x] T018 [P] [US4] Create Typer CLI app in src/cli/agents.py — run (--agent-id, --directive, --step-budget, --token-budget, --model, --wait), list (--status, --agent-id), status <run_id>, stop <run_id>
- [x] T019 [US4] Wire asyncio background task launching in API start endpoint — use asyncio.create_task() to run AgentLoop.run() as background task; store task reference for cancellation on stop

**Checkpoint**: Full management interface — agents can be started, monitored, and stopped via API/CLI/MCP

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Edge cases and hardening across all stories

- [x] T020 Implement infinite-loop detection in src/services/agent_loop.py — if agent encounters N similar items in sequence, force pivot to new sub-topic
- [x] T021 Implement empty-KB handling in src/services/agent_loop.py — when no relevant papers found, report gap and suggest broadening search or ingesting new papers
- [ ] T022 Run quickstart.md validation — execute the CLI and API examples from quickstart.md against a populated KB and verify expected behavior

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — can start immediately
- **Foundational (Phase 2)**: Depends on Phase 1 (T001 for Pydantic models) — BLOCKS all user stories
- **US1 (Phase 3)**: Depends on Phase 2 completion — core loop
- **US2 (Phase 4)**: Depends on Phase 3 (experiment path extends the loop)
- **US3 (Phase 5)**: Depends on Phase 3 (cross-agent awareness extends observe/act phases)
- **US4 (Phase 6)**: Depends on Phase 2 (needs AgentService); can proceed in parallel with US1-US3
- **Polish (Phase 7)**: Depends on Phases 3-6

### Within Each User Story

- Models before services
- Services before endpoints
- Core implementation before integration

### Parallel Opportunities

- T016, T017, T018 (API, MCP, CLI) can all run in parallel — different files, no dependencies
- US4 (Phase 6) can proceed in parallel with US1/US2/US3 since it only depends on Phase 2
- US2 and US3 can proceed in parallel after US1 is complete

---

## Parallel Example: User Story 4

```bash
# Launch all interface tasks together (different files):
Task: "Add REST endpoints in src/api/main.py"
Task: "Add MCP tools in src/mcp/server.py"
Task: "Create CLI in src/cli/agents.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup (T001)
2. Complete Phase 2: Foundational (T002-T004)
3. Complete Phase 3: User Story 1 (T005-T011)
4. **STOP and VALIDATE**: Start agent with `--step-budget 5`, verify research items reference real papers
5. Deploy/demo if ready

### Incremental Delivery

1. Setup + Foundational → Foundation ready
2. Add US1 → Test autonomously → MVP!
3. Add US2 → Experiments work → Deploy
4. Add US3 → Multi-agent collaboration → Deploy
5. Add US4 → Full management interface → Deploy
6. Polish → Hardening → Final

### Summary

- **Total tasks**: 22
- **Phase 1 (Setup)**: 1 task
- **Phase 2 (Foundational)**: 3 tasks
- **Phase 3 (US1 — MVP)**: 7 tasks
- **Phase 4 (US2)**: 2 tasks
- **Phase 5 (US3)**: 2 tasks
- **Phase 6 (US4)**: 4 tasks
- **Phase 7 (Polish)**: 3 tasks
- **Parallel opportunities**: T016/T017/T018; US4 parallel with US1-US3
- **Suggested MVP scope**: Phase 1 + Phase 2 + Phase 3 (US1)
