# Tasks: Job Tracking & Management UI

**Input**: Design documents from `/specs/008-job-tracking-ui/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/

**Tests**: Not explicitly requested — test tasks omitted.

**Organization**: Tasks grouped by user story. US1 (Real-Time Dashboard), US2 (Pause/Resume/Cancel), US3 (Time Estimation), US4 (Polished Design), US5 (Job History), US6 (Job Queue).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., US1, US2)
- Includes exact file paths

## Path Conventions

- **Backend**: `src/` at repository root
- **Frontend**: `frontend/src/`

---

## Phase 1: Setup

**Purpose**: Install dependencies, create file structure

- [ ] T001 Install frontend dependencies: `pnpm add framer-motion @dnd-kit/core @dnd-kit/sortable @dnd-kit/utilities` in frontend/
- [ ] T002 Create directory structure: `frontend/src/components/knowledge/job-tracker/`, `src/models/`, `src/services/job_queue.py`
- [ ] T003 [P] Create Job and Operation Pydantic models in src/models/job.py based on data-model.md entities and contracts/api.yaml schemas
- [ ] T004 [P] Create frontend TypeScript types for Job, Operation, CreateJobRequest in frontend/src/types/api.ts (extend existing file with new interfaces from contracts/api.yaml)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Database tables and core backend infrastructure that ALL user stories depend on

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

- [ ] T005 Add `jobs` and `job_operations` tables to src/storage/database.py — CREATE TABLE statements, indexes, and migration logic per data-model.md SQLite schema
- [ ] T006 Add job CRUD methods to src/storage/database.py: `create_job()`, `update_job_status()`, `get_job()`, `list_jobs()`, `create_job_operations()`, `update_operation()`, `get_job_operations()`, `prune_old_jobs(days=30)`
- [ ] T007 Implement JobQueueManager singleton in src/services/job_queue.py: in-memory deque, `enqueue(job)`, `dequeue()`, `current_job`, `list_queue()`, `remove(job_id)`, background asyncio task that pops and executes jobs sequentially (per research.md R2)
- [ ] T008 Refactor src/services/pipeline_service.py to accept a Job model — wire `PipelineService.run()` to update job/operation status in DB via database methods, update `_active_pipelines` to use Job model instead of PipelineState dataclass
- [ ] T009 Add new API endpoints to src/api/main.py: `POST /jobs` (create+queue), `GET /jobs` (list with filters), `GET /jobs/{jobId}` (detail with operations) per contracts/api.yaml
- [ ] T010 Create useJobs hook in frontend/src/hooks/use-jobs.ts: `useJobs()` polling `GET /jobs` every 2s, `useJob(id)` polling `GET /jobs/{id}` with smart stop on terminal states, `useCreateJob()` mutation calling `POST /jobs`

**Checkpoint**: Foundation ready — can create, list, and monitor jobs through the new API

---

## Phase 3: User Story 1 — Real-Time Job Dashboard (Priority: P1) 🎯 MVP

**Goal**: Display all active jobs with live progress bars, items processed/total, elapsed time, status badges

**Independent Test**: Start a pipeline operation and verify the dashboard shows a job card with live-updating progress

### Implementation for User Story 1

- [ ] T011 [US1] Create JobCard component in frontend/src/components/knowledge/job-tracker/job-card.tsx — displays: job name, status badge, per-operation progress bars, items processed/total, elapsed time. Uses useJob(id) for polling. Maps job statuses to badge variants.
- [ ] T012 [P] [US1] Create OperationProgress component in frontend/src/components/knowledge/job-tracker/operation-progress.tsx — single operation row: name label, progress bar (0-100%), processed/total text, error count badge if >0, error_message tooltip
- [ ] T013 [US1] Create JobTracker main component in frontend/src/components/knowledge/job-tracker/job-tracker.tsx — replaces sync-panel. Sections: active jobs list (JobCards), job creation actions. Uses useJobs() hook. Renders JobCard for each active job.
- [ ] T014 [US1] Create JobActions component in frontend/src/components/knowledge/job-tracker/job-actions.tsx — form to start new jobs: operation checkboxes (sync/extract/embed/kg_extract), batch size selector (100/500/1000/5000), date range inputs for sync, "Start Job" button calling useCreateJob mutation
- [ ] T015 [US1] Update KBDashboard in frontend/src/components/knowledge/kb-dashboard.tsx — replace SyncPanel import/usage with JobTracker component. Remove syncDateRange state (move to JobActions). Keep PipelineOverview, PaperHeatmap, PaperList.
- [ ] T016 [US1] Wire heatmap click → JobActions: pass selected date range from PaperHeatmap onCellClick to JobTracker/JobActions as prefilled date range for sync operation

**Checkpoint**: Dashboard shows live job cards with progress. Users can start jobs and watch real-time updates.

---

## Phase 4: User Story 2 — Pause, Resume & Cancel (Priority: P1)

**Goal**: Users can pause/resume/cancel running jobs with graceful stop

**Independent Test**: Start a pipeline, pause it, verify processing stops, resume it, verify it continues from correct position

### Implementation for User Story 2

- [ ] T017 [US2] Add pause/resume/cancel signals to PipelineState in src/services/pipeline_service.py — add `pause_event: threading.Event` (set=running, clear=paused) and `cancel_flag: bool` to state. Insert `pause_event.wait()` and `cancel_flag` check in each operation loop (`_run_extract`, `_run_embed`, `_run_kg_extract`, `_run_sync`) between items per research.md R1
- [ ] T018 [US2] Add pause/resume/cancel methods to JobQueueManager in src/services/job_queue.py — `pause_job(job_id)` clears pause_event, `resume_job(job_id)` sets pause_event, `cancel_job(job_id)` sets cancel_flag. Update job status in DB on each action. Handle queued jobs (cancel = remove from queue).
- [ ] T019 [US2] Add API endpoints to src/api/main.py: `POST /jobs/{jobId}/pause`, `POST /jobs/{jobId}/resume`, `POST /jobs/{jobId}/cancel` per contracts/api.yaml. Return 409 if job not in valid state for action.
- [ ] T020 [US2] Add pause/resume/cancel mutations to frontend/src/hooks/use-jobs.ts: `usePauseJob()`, `useResumeJob()`, `useCancelJob()` — each calls respective endpoint and invalidates job queries
- [ ] T021 [US2] Add action buttons to JobCard in frontend/src/components/knowledge/job-tracker/job-card.tsx — Pause button (visible when running), Resume button (visible when paused), Cancel button (visible when running/paused/queued) with confirmation dialog. Disable buttons during mutation pending state.

**Checkpoint**: Users can pause, resume, and cancel jobs. Paused jobs show distinct visual state. Cancel shows confirmation.

---

## Phase 5: User Story 3 — Time Estimation & Throughput (Priority: P1)

**Goal**: Display ETA and throughput (items/sec) for running jobs

**Independent Test**: Run a pipeline with 50+ items, verify ETA appears after ~10 items and becomes accurate

### Implementation for User Story 3

- [ ] T022 [US3] Add EWMA throughput tracking to src/services/pipeline_service.py — in each operation's item loop, compute `throughput_ewma = 0.3 * current_rate + 0.7 * previous_ewma` after each item. Calculate `eta_seconds = remaining / throughput_ewma`. Update operation's `throughput`, `eta_seconds`, `last_progress_at` fields. Only start calculating after 10 items processed (per spec). Per research.md R3.
- [ ] T023 [US3] Create TimeEstimate component in frontend/src/components/knowledge/job-tracker/time-estimate.tsx — displays: ETA as human-readable ("~2m 30s remaining"), throughput as "X.X items/s", "Calculating..." state when eta_seconds is null. Format large ETAs as hours/minutes.
- [ ] T024 [US3] Integrate TimeEstimate into OperationProgress in frontend/src/components/knowledge/job-tracker/operation-progress.tsx — show throughput and ETA inline for running operations
- [ ] T025 [US3] Add stall detection to src/services/pipeline_service.py — check `last_progress_at` on each status query. If >60s since last progress and operation is "running", set operation status to "stalled". Auto-recover to "running" if progress resumes. Per research.md R7.
- [ ] T026 [US3] Show stall warning in OperationProgress — if operation status is "stalled", display orange warning icon and "Processing appears stalled" message

**Checkpoint**: Running jobs show accurate ETA and throughput. Stalled operations display warnings.

---

## Phase 6: User Story 4 — Polished Visual Design & Animations (Priority: P1)

**Goal**: Smooth animations, meaningful colors, premium feel

**Independent Test**: Visual inspection — job state transitions animate smoothly, colors are consistent, no jank

### Implementation for User Story 4

- [ ] T027 [P] [US4] Add framer-motion animations to JobCard in frontend/src/components/knowledge/job-tracker/job-card.tsx — wrap in `motion.div` with `layout` prop for reorder animation, `AnimatePresence` for mount/unmount transitions, spring-based progress bar animation
- [ ] T028 [P] [US4] Create consistent color system for job states — define color tokens in JobCard: running=blue-500, paused=amber-500, completed=green-500, failed=red-500, cancelled=gray-400, queued=gray-300, stalled=orange-500. Apply to badges, progress bars, borders, and icons (Lucide).
- [ ] T029 [US4] Add animated status transitions — use `AnimatePresence` with `mode="wait"` for status badge changes. Progress bars use `motion.div` with `transition={{ type: "spring", stiffness: 100 }}`. Fade-in for new job cards, slide-out for completed/cancelled.
- [ ] T030 [US4] Add responsive layout to JobTracker in frontend/src/components/knowledge/job-tracker/job-tracker.tsx — ensure grid/flex layout works down to 768px. Job cards stack vertically on narrow screens. Progress bars scale proportionally.
- [ ] T031 [US4] Add connection status indicator in frontend/src/components/knowledge/job-tracker/connection-status.tsx — track consecutive query failures (3+ = disconnected). Show red banner "Connection lost — retrying..." with pulse animation. Auto-clear on success. Per research.md R8.

**Checkpoint**: All animations smooth at 60fps. States visually distinct. Responsive to 768px.

---

## Phase 7: User Story 5 — Job History (Priority: P2)

**Goal**: Browse and filter past job runs

**Independent Test**: Run several pipelines to completion/failure, verify history shows accurate summaries with working filters

### Implementation for User Story 5

- [ ] T032 [US5] Add history query endpoint logic to `GET /jobs` in src/api/main.py — support `status` filter, `since` date filter, `limit`/`offset` pagination. Return `total` count for pagination UI.
- [ ] T033 [US5] Create JobHistory component in frontend/src/components/knowledge/job-tracker/job-history.tsx — tabbed or toggle view (Active / History). History list shows completed/failed/cancelled jobs. Each row: name, status badge, duration, items processed, error count, timestamp. Expandable detail showing per-operation breakdown.
- [ ] T034 [US5] Add filter controls to JobHistory — status dropdown (all/completed/failed/cancelled), date range picker, sort by (date/duration/status). Filters update query params passed to useJobs hook.
- [ ] T035 [US5] Integrate JobHistory into JobTracker in frontend/src/components/knowledge/job-tracker/job-tracker.tsx — add tabs or toggle: "Active" (job cards + queue) and "History" (JobHistory). Default to Active tab.

**Checkpoint**: History view shows past jobs with filters. Expandable rows show operation details.

---

## Phase 8: User Story 6 — Job Queue & Prioritization (Priority: P2)

**Goal**: Queue multiple jobs, reorder via drag-and-drop, sequential execution

**Independent Test**: Queue multiple jobs while one is running, reorder them, verify execution follows new order

### Implementation for User Story 6

- [ ] T036 [US6] Add reorder endpoint to src/api/main.py: `PUT /jobs/queue/reorder` accepting `{ job_ids: string[] }` — validates all IDs are queued jobs, updates queue_position in DB and in-memory deque order per contracts/api.yaml
- [ ] T037 [US6] Add `reorder_queue(job_ids)` method to JobQueueManager in src/services/job_queue.py — reorder the in-memory deque to match provided ID order, update queue_position in DB
- [ ] T038 [US6] Create JobQueue component in frontend/src/components/knowledge/job-tracker/job-queue.tsx — list of queued jobs using @dnd-kit/sortable. Each item shows: job name, operations badges, drag handle, cancel button. On drag end, call `PUT /jobs/queue/reorder` with new order.
- [ ] T039 [US6] Add `useReorderQueue()` mutation to frontend/src/hooks/use-jobs.ts — calls reorder endpoint, optimistic update of queue order, rollback on failure
- [ ] T040 [US6] Integrate JobQueue into JobTracker in frontend/src/components/knowledge/job-tracker/job-tracker.tsx — show queue section between active jobs and history. Only visible when queued jobs exist. Add framer-motion layout animations for reorder.

**Checkpoint**: Jobs queue correctly, drag-to-reorder works, sequential execution follows queue order.

---

## Phase 9: Polish & Cross-Cutting Concerns

**Purpose**: Final integration, cleanup, edge cases

- [ ] T041 Deprecate old sync components: remove imports of SyncPanel and SyncProgress from frontend/src/components/knowledge/kb-dashboard.tsx. Add deprecation comments to sync-panel.tsx and sync-progress.tsx files.
- [ ] T042 Add job history pruning: call `prune_old_jobs(30)` on application startup in src/api/main.py lifespan handler
- [ ] T043 Handle server restart edge case in src/services/job_queue.py — on startup, query DB for jobs with status "running" or "paused", mark them as "interrupted" (map to "failed" with error "Server restarted"). Reconstruct queue from status="queued" rows ordered by queue_position.
- [ ] T044 Add retry-failed integration: add "Retry Failed" action to JobHistory for failed jobs — creates a new job with same config targeting only failed items at the failed stage
- [ ] T045 [P] Verify responsive design at 768px breakpoint across all job-tracker components
- [ ] T046 Run quickstart.md validation — verify all API endpoints work via curl, start/pause/resume/cancel lifecycle, queue reorder

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: No dependencies — start immediately
- **Phase 2 (Foundational)**: Depends on Phase 1 completion — BLOCKS all user stories
- **Phases 3-6 (P1 stories)**: All depend on Phase 2. US1 should be first (MVP). US2/US3/US4 can start after US1 or in parallel.
- **Phases 7-8 (P2 stories)**: Depend on Phase 2. Can run in parallel with P1 stories but best after US1.
- **Phase 9 (Polish)**: Depends on all story phases complete

### User Story Dependencies

- **US1 (Dashboard)**: After Phase 2 — no story dependencies. **This is the MVP.**
- **US2 (Pause/Resume)**: After Phase 2 — independent but best after US1 (needs JobCard to show buttons)
- **US3 (Time Estimation)**: After Phase 2 — independent but best after US1 (needs OperationProgress to show ETA)
- **US4 (Polish)**: After US1 — adds animations/colors to existing components
- **US5 (History)**: After Phase 2 — independent, adds new view
- **US6 (Queue)**: After Phase 2 — independent, adds new component

### Within Each User Story

- Backend changes before frontend
- Models/services before API endpoints
- Hooks before components
- Core implementation before integration into parent components

### Parallel Opportunities

- T003 + T004 (models + types) in parallel
- T011 + T012 (JobCard + OperationProgress) in parallel
- T027 + T028 (animations + color system) in parallel
- US5 and US6 can run fully in parallel

---

## Parallel Example: User Story 1

```bash
# After Phase 2, launch in parallel:
Task: "Create OperationProgress component in frontend/src/components/knowledge/job-tracker/operation-progress.tsx"
Task: "Create JobActions component in frontend/src/components/knowledge/job-tracker/job-actions.tsx"

# Then sequentially:
Task: "Create JobCard component (depends on OperationProgress)"
Task: "Create JobTracker main component (depends on JobCard + JobActions)"
Task: "Update KBDashboard (depends on JobTracker)"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup
2. Complete Phase 2: Foundational (DB tables, queue manager, API, hook)
3. Complete Phase 3: User Story 1 (JobCard, JobTracker, JobActions)
4. **STOP and VALIDATE**: Start a job, verify real-time dashboard works
5. Deploy/demo — users can now see job progress

### Incremental Delivery

1. Setup + Foundational → Foundation ready
2. US1 (Dashboard) → **MVP!** Users see live progress
3. US2 (Pause/Resume) → Users control jobs
4. US3 (Time Estimation) → Users see ETA
5. US4 (Polish) → Premium feel
6. US5 (History) → Browse past runs
7. US6 (Queue) → Manage multiple jobs
8. Polish → Edge cases, cleanup

---

## Notes

- [P] tasks = different files, no dependencies
- [Story] label maps task to specific user story
- Each user story is independently completable and testable
- Commit after each task or logical group
- Stop at any checkpoint to validate story independently
