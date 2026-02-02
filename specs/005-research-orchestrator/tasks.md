# Tasks: Research Orchestrator

**Input**: Design documents from `/specs/005-research-orchestrator/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/

**Tests**: Not requested — no test tasks included.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., US1, US2, US3)
- Include exact file paths in descriptions

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: New Pydantic models for orchestrator structured outputs

- [X] T001 Create Pydantic orchestrator models (SubTopic, ResearchPlan, OrchestratorAction, OrchestratorResponse, ChatMessageRole) in src/models/orchestrator_models.py

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Database schema and orchestrator service CRUD that ALL user stories depend on

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

- [X] T002 Add orchestrator_sessions and chat_messages tables to Database._create_tables() in src/storage/database.py — include all fields and indexes from data-model.md; add orchestrator_session_id column to agent_runs table
- [X] T003 Add CRUD methods to Database: insert_orchestrator_session, update_orchestrator_session, get_orchestrator_session, list_orchestrator_sessions, insert_chat_message, get_chat_messages, get_active_orchestrator_session in src/storage/database.py
- [X] T004 Implement OrchestratorService class (create_session, get_session, list_sessions, update_session, add_message, get_messages, get_or_create_active_session) in src/services/orchestrator_service.py

**Checkpoint**: Foundation ready — orchestrator session CRUD works, schema in place

---

## Phase 3: User Story 1 — User Chats with Orchestrator (Priority: P1) 🎯 MVP

**Goal**: User converses with orchestrator via chat to define research goals. Orchestrator decomposes goals into sub-topics via LLM.

**Independent Test**: Open chat, send a research goal, receive a structured decomposition. Send follow-up to refine. Verify history persists.

### Implementation for User Story 1

- [X] T005 [US1] Implement orchestrator LLM interaction in src/services/orchestrator_loop.py — OrchestratorLoop class with process_message(session_id, user_message) method that builds context (system prompt + plan + recent messages + summary), calls LLMProvider.generate_structured() with OrchestratorResponse model, executes returned actions, stores messages
- [X] T006 [US1] Implement context window management in src/services/orchestrator_loop.py — _build_context() method: load last 10 messages verbatim + context_summary; _update_summary() method: when message count > 20, generate rolling summary via LLM and store in session.context_summary
- [X] T007 [US1] Implement goal decomposition action in src/services/orchestrator_loop.py — when OrchestratorResponse contains action "decompose_goal", parse sub-topics into ResearchPlan, store in session.research_plan, return plan description in chat response
- [X] T008 [US1] Implement plan update action in src/services/orchestrator_loop.py — when OrchestratorResponse contains action "update_plan", modify specific sub-topics (add/remove/reprioritize) in the session's research_plan

**Checkpoint**: Core chat loop works — user can converse with orchestrator and get goal decomposition

---

## Phase 4: User Story 2 — Orchestrator Launches and Manages Agents (Priority: P1)

**Goal**: Orchestrator spawns research agents per sub-topic, monitors them, reports status changes in chat.

**Independent Test**: Set a research goal, confirm the plan, verify multiple agent runs created with distinct directives. Check orchestrator reports status.

### Implementation for User Story 2

- [X] T009 [US2] Implement spawn_agent action in src/services/orchestrator_loop.py — when OrchestratorResponse contains action "spawn_agent", use AgentService.create_run() with sub-topic directive and allocated budget, set orchestrator_session_id on the run, launch AgentLoop.run() as asyncio task, update ResearchPlan with assigned agent_run_id
- [X] T010 [US2] Implement agent status monitoring in src/services/orchestrator_loop.py — _check_agent_statuses(session_id) method: query all agent_runs for this session, detect status changes since last check, trigger orchestrator LLM call with status update context if changes found
- [X] T011 [US2] Implement background polling task in src/services/orchestrator_loop.py — start_monitoring(session_id) launches an asyncio task that calls _check_agent_statuses() every 30 seconds; stop_monitoring() cancels the task; polling task is started when first agent is spawned
- [X] T012 [US2] Implement stop_agent action in src/services/orchestrator_loop.py — when OrchestratorResponse contains action "stop_agent", use AgentService.stop_run() for the specified agent, update ResearchPlan sub-topic status

**Checkpoint**: Orchestrator can spawn agents, monitor them, and report completions

---

## Phase 5: User Story 3 — Fleet Control (Priority: P2)

**Goal**: User can pause/resume/stop all agents via chat commands or API. Selective control of individual agents.

**Independent Test**: Launch 3 agents, issue "pause all", verify all stop. Issue "resume all", verify new runs continue the work.

### Implementation for User Story 3

- [X] T013 [US3] Implement fleet control methods in src/services/orchestrator_service.py — pause_all(session_id): stop all running agents, store their state for resume; resume_all(session_id): create new runs continuing stopped agents' work with remaining budgets; stop_all(session_id): permanently stop all agents
- [X] T014 [US3] Wire fleet control actions in src/services/orchestrator_loop.py — when OrchestratorResponse contains actions "pause_all", "resume_all", "stop_all", or "stop_agent_by_topic", call corresponding OrchestratorService methods and report results in chat

**Checkpoint**: Fleet control works — pause/resume/stop via chat and direct API

---

## Phase 6: User Story 4 — Cross-Agent Synthesis (Priority: P2)

**Goal**: Orchestrator reads full research room and produces synthesis items referencing multiple agents' findings.

**Independent Test**: Run 2 agents until they produce items, ask orchestrator "synthesize", verify cross-cutting insight posted.

### Implementation for User Story 4

- [X] T015 [US4] Implement synthesis action in src/services/orchestrator_loop.py — _synthesize(session_id): gather all research items from session's agents via ResearchService, build synthesis prompt with items grouped by agent/topic, call LLM to generate synthesis, post as research item of type "synthesis" threaded under session directive
- [X] T016 [US4] Implement gap detection in synthesis in src/services/orchestrator_loop.py — after synthesis, identify sub-topics not yet covered, suggest spawning new agents for gaps; wire to "synthesize" action in OrchestratorResponse

**Checkpoint**: Orchestrator synthesizes cross-agent findings and identifies gaps

---

## Phase 7: User Story 5 — Global Budget Management (Priority: P3)

**Goal**: Global token/step budgets enforced across all sub-agents, with proactive wind-down at 80%.

**Independent Test**: Set global budget, spawn 3 agents, verify budgets sum ≤ global limit. Verify wind-down at 80%.

### Implementation for User Story 5

- [X] T017 [US5] Implement budget allocation in src/services/orchestrator_loop.py — when spawning agents, allocate budgets from global pool proportionally by sub-topic count; track total_tokens_used and total_steps_used in session by summing agent_runs
- [X] T018 [US5] Implement proactive budget enforcement in src/services/orchestrator_loop.py — in _check_agent_statuses(), compute global budget consumption; at 80% threshold, trigger LLM evaluation to decide which agents to wind down; at 95%, force-stop all remaining agents

**Checkpoint**: Budget management works — allocation, tracking, and proactive wind-down

---

## Phase 8: Interfaces — API, MCP, CLI, UI (Priority: P1-P3)

**Purpose**: Expose orchestrator functionality through all management interfaces. Can run in parallel with user stories after Phase 2.

### Implementation

- [X] T019 [P] Add REST endpoints to src/api/main.py — POST /orchestrator/sessions, GET /orchestrator/sessions, GET /orchestrator/sessions/{session_id}, POST /orchestrator/sessions/{session_id}/chat, GET /orchestrator/sessions/{session_id}/chat, POST /orchestrator/sessions/{session_id}/pause-all, POST /orchestrator/sessions/{session_id}/resume-all, POST /orchestrator/sessions/{session_id}/stop-all, POST /orchestrator/sessions/{session_id}/synthesize
- [X] T020 [P] Add MCP tools to src/mcp/server.py — orchestrator_chat, orchestrator_status, orchestrator_pause_all, orchestrator_resume_all, orchestrator_stop_all per contracts/api-endpoints.md
- [X] T021 [P] Create Typer CLI app in src/cli/orchestrator.py — chat send (--session-id, message), chat history (--session-id, --limit), status (session_id), pause-all (session_id), resume-all (session_id), stop-all (session_id), sessions list (--status)
- [X] T022 Create orchestrator chat UI page in src/ui/templates/orchestrator/chat.html — chat message list, input form (POST via HTMX), side panel for agent status cards; follow existing Jinja2+HTMX patterns from agents/run.html
- [X] T023 Add UI routes to src/ui/routes.py — GET /ui/orchestrator (main page, redirects to active session or creates new), GET /ui/orchestrator/sessions/{session_id} (chat view), POST /ui/orchestrator/chat (send message via HTMX)
- [X] T024 Create HTMX partials in src/ui/templates/partials/ — orchestrator_chat.html (message list, polled every 3s), orchestrator_agents.html (agent status sidebar, polled every 5s)
- [X] T025 Add "Orchestrator" navigation link to src/ui/templates/base.html and add orchestrator-specific CSS badges/styles to src/ui/static/styles.css

**Checkpoint**: Full management interface — orchestrator accessible via Web UI, API, MCP, and CLI

---

## Phase 9: Polish & Cross-Cutting Concerns

**Purpose**: Edge cases and hardening across all stories

- [X] T026 Implement singleton enforcement in src/services/orchestrator_service.py — get_or_create_active_session() returns existing active session or creates new; prevent multiple active sessions
- [X] T027 Implement empty-KB handling in src/services/orchestrator_loop.py — when agents report no papers found, orchestrator advises user to ingest papers first
- [X] T028 Implement agent failure reporting in src/services/orchestrator_loop.py — when an agent fails, orchestrator reports failure reason in chat and suggests adjusting directive or model
- [X] T029 Implement max concurrent agents limit (5) in src/services/orchestrator_loop.py — when spawning would exceed limit, queue the sub-topic and spawn when a slot frees up
- [X] T030 Run quickstart.md validation — execute CLI, API, and UI examples from quickstart.md and verify expected behavior

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — can start immediately
- **Foundational (Phase 2)**: Depends on Phase 1 (T001 for models) — BLOCKS all user stories
- **US1 (Phase 3)**: Depends on Phase 2 — core chat loop
- **US2 (Phase 4)**: Depends on Phase 3 (agent spawning extends the chat loop)
- **US3 (Phase 5)**: Depends on Phase 4 (fleet control needs agents to control)
- **US4 (Phase 6)**: Depends on Phase 4 (synthesis needs agent outputs)
- **US5 (Phase 7)**: Depends on Phase 4 (budget management needs agent spawning)
- **Interfaces (Phase 8)**: Depends on Phase 2 (needs OrchestratorService); T019-T021 can proceed in parallel with user stories; T022-T025 benefit from US1 being complete
- **Polish (Phase 9)**: Depends on Phases 3-8

### Within Each User Story

- Models before services
- Services before endpoints
- Core implementation before integration

### Parallel Opportunities

- T019, T020, T021 (API, MCP, CLI) can all run in parallel — different files
- US3 and US4 can proceed in parallel after US2 is complete
- US5 can proceed in parallel with US3/US4 after US2 is complete
- T022, T023, T024, T025 (UI tasks) are sequential (same files)

---

## Implementation Strategy

### MVP First (User Story 1 + 2 + Interfaces)

1. Complete Phase 1: Setup (T001)
2. Complete Phase 2: Foundational (T002-T004)
3. Complete Phase 3: User Story 1 — Chat (T005-T008)
4. Complete Phase 4: User Story 2 — Agent Management (T009-T012)
5. Complete Phase 8: Interfaces (T019-T025)
6. **STOP and VALIDATE**: Chat with orchestrator, confirm plan, spawn agents, verify monitoring
7. Deploy/demo if ready

### Incremental Delivery

1. Setup + Foundational → Foundation ready
2. Add US1 → Chat works → Testable
3. Add US2 → Agent spawning → MVP!
4. Add Interfaces → Full access → Deploy
5. Add US3 → Fleet control → Deploy
6. Add US4 + US5 → Synthesis + budgets → Deploy
7. Polish → Hardening → Final

### Summary

- **Total tasks**: 30
- **Phase 1 (Setup)**: 1 task
- **Phase 2 (Foundational)**: 3 tasks
- **Phase 3 (US1 — Chat)**: 4 tasks
- **Phase 4 (US2 — Agent Mgmt)**: 4 tasks
- **Phase 5 (US3 — Fleet Control)**: 2 tasks
- **Phase 6 (US4 — Synthesis)**: 2 tasks
- **Phase 7 (US5 — Budget)**: 2 tasks
- **Phase 8 (Interfaces)**: 7 tasks
- **Phase 9 (Polish)**: 5 tasks
- **Parallel opportunities**: T019/T020/T021; US3/US4/US5 after US2
- **Suggested MVP scope**: Phase 1 + Phase 2 + Phase 3 + Phase 4 + Phase 8
