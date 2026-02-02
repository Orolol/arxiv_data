# Tasks: React Research UI

**Input**: Design documents from `/specs/006-react-research-ui/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/

**Tests**: Not requested — no test tasks included.

**Organization**: Tasks grouped by user story. US4 (Navigation/Layout) is merged into Phase 2 (Foundational) since it is the shell that all other stories plug into.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., US1, US2, US3)
- Include exact file paths in descriptions

---

## Phase 1: Setup

**Purpose**: Initialize React project with all tooling and dependencies

- [x] T001 Initialize Vite + React + TypeScript project in `frontend/` with `pnpm create vite@latest frontend --template react-ts`
- [x] T002 Install core dependencies: `react@19`, `@tanstack/react-query`, `@tanstack/react-router`, `zustand` in `frontend/package.json`
- [x] T003 Initialize Tailwind CSS 4 and shadcn/ui — run `npx shadcn@latest init` and configure `frontend/components.json`, `frontend/tailwind.config.ts`, `frontend/src/globals.css` with sober dark/neutral theme
- [x] T004 Configure Vite dev proxy for `/api/*` and `/ws/*` to `localhost:8000` in `frontend/vite.config.ts`
- [x] T005 [P] Add shadcn/ui base components: button, card, input, textarea, scroll-area, badge, separator, tooltip, dialog, dropdown-menu, tabs, sheet, skeleton into `frontend/src/components/ui/`
- [x] T006 [P] Create TypeScript types matching backend API responses in `frontend/src/types/api.ts` (ResearchSession, ChatMessage, Citation, AgentTask, Paper, PipelineStats, PipelineJob, LLMConfig, AppConfig)
- [x] T007 [P] Create WebSocket message types in `frontend/src/types/ws.ts` (WSMessage union type per websocket-protocol.md)

**Checkpoint**: Project builds, dev server starts, shadcn components available, types defined.

---

## Phase 2: Foundational — App Shell & Navigation (US4, P1)

**Purpose**: Build the application shell, routing, API layer, and WebSocket infrastructure. Corresponds to User Story 4 (Navigation and Layout) which is foundational for all other stories.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [x] T008 Create API fetch wrapper with base URL handling and error parsing in `frontend/src/lib/api.ts`
- [x] T009 Create WebSocket client class with connect, disconnect, send, auto-reconnect (exponential backoff 1s→30s), heartbeat (ping/30s), and message parsing in `frontend/src/lib/ws.ts`
- [x] T010 [P] Create `useWebSocket` hook wrapping ws.ts with React lifecycle (connect on mount, disconnect on unmount, message callback) in `frontend/src/hooks/use-websocket.ts`
- [x] T011 [P] Create zustand session store (activeSessionId, sidebarOpen, currentView) in `frontend/src/stores/session-store.ts`
- [x] T012 [P] Create shadcn `cn()` utility in `frontend/src/lib/utils.ts`
- [x] T013 Configure TanStack Router with three routes: `/` (research), `/knowledge`, `/settings` in `frontend/src/app.tsx`
- [x] T014 Build sidebar navigation component with icons for Research, Knowledge Base, Settings — active state highlighting in `frontend/src/components/layout/sidebar.tsx`
- [x] T015 Build app shell layout (sidebar + main content area) in `frontend/src/components/layout/app-shell.tsx`
- [x] T016 Build header component showing current view title and session info in `frontend/src/components/layout/header.tsx`
- [x] T017 Wire app shell into `frontend/src/main.tsx` with TanStack QueryClientProvider and Router
- [x] T018 Create page shells: `frontend/src/pages/research.tsx`, `frontend/src/pages/knowledge.tsx`, `frontend/src/pages/settings.tsx` with placeholder content to verify routing

**Checkpoint**: App loads with sidebar navigation. Switching between 3 views works with no state loss. Vite proxy forwards to backend.

---

## Phase 3: User Story 1 — Research Conversation with Agent Visibility (Priority: P1) 🎯 MVP

**Goal**: Full research chat with real-time agent activity panel. User can create sessions, send messages, see agents working, receive streamed responses with citations.

**Independent Test**: Create a session, ask a question, observe agents dispatched in the side panel, receive an answer with paper citations.

### Implementation for User Story 1

- [x] T019 [US1] Create `useOrchestrator` hook managing session chat state: messages array, streaming content buffer, agents map, send/receive via WebSocket, load history via REST in `frontend/src/hooks/use-orchestrator.ts`
- [x] T020 [P] [US1] Build session list component — fetches `GET /orchestrator/sessions`, displays sessions with title/date/status, create new session button, click to select in `frontend/src/components/chat/session-list.tsx`
- [x] T021 [P] [US1] Build message bubble component — renders user or orchestrator message, supports markdown rendering, displays citations as linked paper references in `frontend/src/components/chat/message-bubble.tsx`
- [x] T022 [US1] Build message list component — scrollable container, auto-scroll on new messages, renders MessageBubble for each message, shows streaming indicator during orchestrator response in `frontend/src/components/chat/message-list.tsx`
- [x] T023 [P] [US1] Build chat input component — textarea with send button, Ctrl+Enter to send, disabled while orchestrator is responding in `frontend/src/components/chat/chat-input.tsx`
- [x] T024 [P] [US1] Build agent card component — displays single agent: sub_topic, status badge (pending/running/complete/failed with colors), current_step, progress (steps_completed/steps_budget), papers consulted count in `frontend/src/components/chat/agent-card.tsx`
- [x] T025 [US1] Build agent panel component — side panel listing all agents for current session via AgentCard, updates in real time from WebSocket events (agent_spawned, agent_progress, agent_complete, agent_failed) in `frontend/src/components/chat/agent-panel.tsx`
- [x] T026 [US1] Build chat view layout — split layout with conversation (message-list + chat-input) on the left (~65%) and agent-panel on the right (~35%), resizable or fixed in `frontend/src/components/chat/chat-view.tsx`
- [x] T027 [US1] Wire chat view into research page — session-list as collapsible sidebar/sheet, chat-view as main content, handle session selection and creation, empty state guiding to create first session in `frontend/src/pages/research.tsx`
- [x] T028 [US1] Handle empty knowledge base edge case — when KB stats show 0 papers, display prominent banner in chat view linking to Knowledge Base page in `frontend/src/components/chat/chat-view.tsx`
- [x] T029 [US1] Handle WebSocket disconnection — show reconnection indicator overlay, auto-reconnect per protocol, refetch chat history on reconnect in `frontend/src/hooks/use-orchestrator.ts`

**Checkpoint**: Full research chat functional. Create session → send question → see agents working → receive streamed answer with citations. Session persistence across view switches.

---

## Phase 4: User Story 2 — Knowledge Base Management (Priority: P2)

**Goal**: Dashboard showing pipeline stats, ability to launch ingestion jobs, monitor paper processing in real time.

**Independent Test**: Navigate to KB view, see pipeline stage counters, launch an ingestion job, observe papers progressing through stages.

### Implementation for User Story 2

- [x] T030 [US2] Create `usePipeline` hook — fetches `GET /stats` and `GET /metrics` with TanStack Query refetchInterval(2000ms), provides pipeline stats and active jobs in `frontend/src/hooks/use-pipeline.ts`
- [x] T031 [P] [US2] Build pipeline stats component — 4 stat cards showing pending extraction/embedding/kg/complete counts with visual indicators (colors, progress bars) in `frontend/src/components/knowledge/pipeline-stats.tsx`
- [x] T032 [P] [US2] Build ingestion form component — input for arXiv IDs (comma-separated or one per line), search query input, submit button calling `POST /pipeline/run`, success/error feedback in `frontend/src/components/knowledge/ingestion-form.tsx`
- [x] T033 [P] [US2] Build paper status component — single paper row showing title, arxiv_id, extraction/embedding/kg status badges, error message if failed, retry button in `frontend/src/components/knowledge/paper-status.tsx`
- [x] T034 [US2] Build paper list component — fetches `POST /papers/filter` with status filters, paginated/scrollable list of PaperStatus rows, filter tabs (all/pending/failed/complete) in `frontend/src/components/knowledge/paper-list.tsx`
- [x] T035 [US2] Build KB dashboard layout — pipeline stats at top, ingestion form, paper list below, active pipeline job progress if running in `frontend/src/components/knowledge/kb-dashboard.tsx`
- [x] T036 [US2] Wire KB dashboard into knowledge page in `frontend/src/pages/knowledge.tsx`

**Checkpoint**: Pipeline stats visible and auto-refreshing. Can launch ingestion, see papers in pipeline, filter by status, see errors and retry.

---

## Phase 5: User Story 3 — System Configuration (Priority: P3)

**Goal**: Configuration panel for 3 LLM roles and general settings, with validation and persistence.

**Independent Test**: Navigate to settings, change orchestrator model, save, verify change persists after page reload.

### Backend Prerequisite

- [x] T037 [US3] Add 3 config API endpoints in `src/api/main.py`: `GET /config` (returns current AppConfig), `PUT /config` (validates + updates + persists to env/file), `POST /config/validate` (validates without applying). Read from `config/settings.py`, persist changes to a `config/overrides.json` file that settings.py loads on startup.

### Implementation for User Story 3

- [x] T038 [P] [US3] Build LLM config card component — form for one LLM role: model selector (text input or dropdown), temperature slider (0-2), max_tokens input, provider display, API key status indicator in `frontend/src/components/config/llm-config-card.tsx`
- [x] T039 [P] [US3] Build settings form component — general settings: embedding model, arXiv categories multi-select, sync interval, log level dropdown in `frontend/src/components/config/settings-form.tsx`
- [x] T040 [US3] Build config view — fetches `GET /config`, renders 3 LLM config cards (Knowledge Graph, Agents, Orchestrator) + general settings form, save button calling `PUT /config` with validation feedback (toast on success, inline errors on failure) in `frontend/src/components/config/config-view.tsx`
- [x] T041 [US3] Wire config view into settings page in `frontend/src/pages/settings.tsx`

**Checkpoint**: All 3 LLM roles configurable. Validation works. Changes persist across restarts.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Edge cases, performance, and visual refinements

- [x] T042 [P] Add loading skeletons for all data-fetching states (session list, message history, pipeline stats, config) using shadcn Skeleton component across all pages
- [x] T043 [P] Add empty states with helpful guidance for: no sessions, no papers, no config changes
- [x] T044 [P] Add toast notifications for: config saved, pipeline started, ingestion queued, errors — using shadcn toast/sonner
- [x] T045 Responsive layout adjustments — collapse sidebar to icons on small screens, stack chat+agent panel vertically on narrow viewports in `frontend/src/components/layout/app-shell.tsx`
- [x] T046 Configure FastAPI to serve `frontend/dist/` as static files for production deployment in `src/api/main.py` (mount StaticFiles)
- [ ] T047 Add keyboard shortcuts: Ctrl+1/2/3 for view switching, Ctrl+N for new session, Escape to close sheets/dialogs

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: No dependencies — start immediately
- **Phase 2 (Foundational/US4)**: Depends on Phase 1 completion — BLOCKS all user stories
- **Phase 3 (US1)**: Depends on Phase 2 — can start immediately after
- **Phase 4 (US2)**: Depends on Phase 2 — can run in parallel with Phase 3
- **Phase 5 (US3)**: Depends on Phase 2 — can run in parallel with Phase 3/4. T037 (backend) has no frontend dependency.
- **Phase 6 (Polish)**: Depends on Phases 3-5 being complete

### User Story Dependencies

- **US4 (Navigation)**: Foundational — built in Phase 2, no story dependencies
- **US1 (Research Chat)**: Independent after Phase 2. Core MVP.
- **US2 (Knowledge Base)**: Independent after Phase 2. No dependency on US1.
- **US3 (Configuration)**: Independent after Phase 2. Requires backend addition (T037).

### Within Each User Story

- Hooks/state before components
- Leaf components (card, bubble) before container components (list, panel)
- Container components before page-level layout
- Page wiring last

### Parallel Opportunities

- T005, T006, T007 can run in parallel (Phase 1)
- T010, T011, T012 can run in parallel (Phase 2)
- T020, T021, T023, T024 can run in parallel (Phase 3 — leaf components)
- T031, T032, T033 can run in parallel (Phase 4 — leaf components)
- T038, T039 can run in parallel (Phase 5 — leaf components)
- T042, T043, T044 can run in parallel (Phase 6)
- US1, US2, US3 can all proceed in parallel after Phase 2

---

## Parallel Example: User Story 1

```bash
# Launch all leaf components together:
Task: "Build session-list in frontend/src/components/chat/session-list.tsx"
Task: "Build message-bubble in frontend/src/components/chat/message-bubble.tsx"
Task: "Build chat-input in frontend/src/components/chat/chat-input.tsx"
Task: "Build agent-card in frontend/src/components/chat/agent-card.tsx"

# Then containers (depend on leaf components):
Task: "Build message-list in frontend/src/components/chat/message-list.tsx"
Task: "Build agent-panel in frontend/src/components/chat/agent-panel.tsx"

# Then layout (depends on containers):
Task: "Build chat-view in frontend/src/components/chat/chat-view.tsx"

# Then page wiring:
Task: "Wire into research page frontend/src/pages/research.tsx"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup
2. Complete Phase 2: Foundational (app shell + routing + API/WS infra)
3. Complete Phase 3: User Story 1 (research chat)
4. **STOP and VALIDATE**: Create session, chat with orchestrator, see agents, get citations
5. Deploy/demo — core research workflow is usable

### Incremental Delivery

1. Setup + Foundational → App shell with navigation
2. Add US1 → Research chat functional (MVP!)
3. Add US2 → Knowledge base management
4. Add US3 → Configuration panel
5. Polish → Loading states, toasts, keyboard shortcuts, responsive

---

## Notes

- [P] tasks = different files, no dependencies
- [Story] label maps task to specific user story
- Each user story independently completable and testable after Phase 2
- Backend is largely unchanged — only T037 adds new endpoints
- Commit after each task or logical group
- Stop at any checkpoint to validate story independently
