# Tasks: Knowledge Base Sync Dashboard

**Input**: Design documents from `/specs/007-kb-sync-dashboard/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., US1, US2, US3)
- Include exact file paths in descriptions

## Phase 1: Setup

**Purpose**: Shared types and backend infrastructure needed across all stories

- [X] T001 Add `by_kg_status` grouping to `get_stats()` in src/storage/database.py — query `kg_status` column grouped by status, add result to stats dict
- [X] T002 Add `get_weekly_paper_counts(year_from, year_to)` query to src/storage/database.py — SQL grouping papers by `strftime('%Y', published_date)` and `strftime('%W', published_date)`, returning year/week/count rows
- [X] T003 Create `arxiv_weekly_counts` table in src/storage/database.py — schema: (year INTEGER, week INTEGER, count INTEGER, fetched_at TEXT), PK (year, week), add to `_ensure_tables()`
- [X] T004 [P] Add `get_arxiv_weekly_counts(year_from, year_to)` and `upsert_arxiv_weekly_count(year, week, count)` methods to src/storage/database.py
- [X] T005 [P] Update frontend TypeScript types in frontend/src/types/api.ts — add `PipelineStageStatus`, `HeatmapWeek`, `HeatmapResponse`, `SyncResponse`, `RetryResponse`, `ArxivCountsStatus` types per contracts/api-endpoints.md

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Backend endpoints that all frontend stories depend on

**⚠️ CRITICAL**: No user story frontend work can begin until backend endpoints are ready

- [X] T006 Enhance `GET /stats` endpoint in src/api/main.py — include `by_kg_status` in response (uses T001)
- [X] T007 Implement `GET /stats/heatmap` endpoint in src/api/main.py — accepts `year_from`/`year_to` query params, calls `get_weekly_paper_counts()` and `get_arxiv_weekly_counts()`, joins results into `HeatmapResponse` with `weeks`, `year_range`, `max_local_count`, `max_arxiv_count` per contract
- [X] T008 [P] Add `fetch_date_range(date_from, date_to, max_results)` method to src/collectors/arxiv_fetcher.py — use arXiv API `submittedDate:[from TO to]` query syntax, return `Iterator[Paper]`
- [X] T009 Implement `POST /sync/date-range` endpoint in src/api/main.py — accepts `date_from`/`date_to`, creates pipeline with sync operation using `fetch_date_range()`, returns `pipeline_id` and status
- [X] T010 Implement `POST /sync/catch-up` endpoint in src/api/main.py — reads last sync date from `sync_state` table, delegates to existing `fetch_incremental()` via pipeline, returns `pipeline_id`
- [X] T011 [P] Implement `POST /pipeline/retry-failed` endpoint in src/api/main.py — accepts `stage` (extraction/embedding/kg_extraction), resets matching failed papers to pending in DB, triggers pipeline for that stage
- [X] T012 [P] Add `reset_failed_papers(stage)` method to src/storage/database.py — UPDATE papers SET {stage}_status='pending' WHERE {stage}_status='failed', return count of reset rows
- [X] T013 [P] Create OAI-PMH fetcher in src/collectors/oai_pmh_fetcher.py — class `OaiPmhFetcher` with `fetch_weekly_counts(year_from, year_to)` method: query `https://export.arxiv.org/oai2` using `ListIdentifiers` verb with `from`/`until` date params, handle resumption tokens, count records per ISO week, store via `upsert_arxiv_weekly_count()`
- [X] T014 Implement `POST /arxiv/refresh-counts` endpoint in src/api/main.py — accepts `year_from`/`year_to`, runs `OaiPmhFetcher.fetch_weekly_counts()` in background, returns status and weeks_to_fetch
- [X] T015 [P] Implement `GET /arxiv/counts-status` endpoint in src/api/main.py — query `arxiv_weekly_counts` table for total cached weeks, min/max week, last fetched_at

**Checkpoint**: All backend endpoints ready — frontend implementation can begin

---

## Phase 3: User Story 1 - Pipeline Status Dashboard (Priority: P1) 🎯 MVP

**Goal**: Detailed, precise pipeline status view showing paper counts per stage and status with auto-refresh

**Independent Test**: Navigate to `/knowledge` and verify pipeline stage counts match database state

### Implementation for User Story 1

- [X] T016 [P] [US1] Update `use-pipeline.ts` hook in frontend/src/hooks/use-pipeline.ts — fetch `GET /stats` (enhanced with `by_kg_status`), expose typed `PipelineStageStatus` data for extraction/embedding/kg stages, keep 3s refetch interval
- [X] T017 [US1] Create `pipeline-overview.tsx` in frontend/src/components/knowledge/pipeline-overview.tsx — display 4 pipeline stages (total/downloaded, extraction, embedding, KG) as cards/rows, each showing pending/completed/failed counts with color-coded badges, failed counts highlighted in red, progress bar per stage (completed/total ratio), empty state message when total_papers=0
- [X] T018 [US1] Update `kb-dashboard.tsx` in frontend/src/components/knowledge/kb-dashboard.tsx — replace old `PipelineStatsView` with new `PipelineOverview` component, restructure layout for new dashboard sections (pipeline overview at top, heatmap placeholder, sync placeholder, paper list at bottom)

**Checkpoint**: Pipeline overview fully functional and auto-refreshing

---

## Phase 4: User Story 2 - Paper Collection Heatmap (Priority: P2)

**Goal**: GitHub-style weekly heatmap showing temporal paper coverage with arXiv comparison data

**Independent Test**: View heatmap and verify weekly counts match papers grouped by published_date

### Implementation for User Story 2

- [X] T019 [P] [US2] Create `use-heatmap.ts` hook in frontend/src/hooks/use-heatmap.ts — fetch `GET /stats/heatmap` with year_from/year_to params via TanStack Query, expose `weeks` array, `yearRange`, `maxLocalCount`, `maxArxivCount`, 30s stale time
- [X] T020 [US2] Create `paper-heatmap.tsx` in frontend/src/components/knowledge/paper-heatmap.tsx — custom SVG component rendering GitHub-style grid: years as rows (labels on left), weeks 1-52 as columns, each cell a colored rect with intensity based on `local_count / maxLocalCount`, 5-level color scale using shadcn theme colors, legend showing color scale, scrollable/navigable for multiple years, cell onClick handler that emits `(year, week, weekStart, weekEnd)` event
- [X] T021 [P] [US2] Create `heatmap-tooltip.tsx` in frontend/src/components/knowledge/heatmap-tooltip.tsx — positioned tooltip showing: week date range (Mon-Sun), local paper count, arXiv total count (if available), coverage percentage (local/arxiv * 100), styled with shadcn Popover or custom positioned div
- [X] T022 [US2] Integrate heatmap into `kb-dashboard.tsx` in frontend/src/components/knowledge/kb-dashboard.tsx — add heatmap section between pipeline overview and paper list, pass onCellClick handler (will be wired to sync in US3)

**Checkpoint**: Heatmap renders correctly, tooltips show data, cells are clickable

---

## Phase 5: User Story 3 - Sync Management (Priority: P3)

**Goal**: Interactive sync management: catch-up, date-range sync from heatmap clicks, retry failed, with progress tracking

**Independent Test**: Click a heatmap cell, confirm sync starts, verify papers appear after completion

### Implementation for User Story 3

- [X] T023 [P] [US3] Create `sync-progress.tsx` in frontend/src/components/knowledge/sync-progress.tsx — polls `GET /pipeline/{id}/status` while sync is active, displays progress bar with operation status (fetched N papers, processing...), shows error message on failure with retry option, auto-hides on completion
- [X] T024 [US3] Create `sync-panel.tsx` in frontend/src/components/knowledge/sync-panel.tsx — sync management panel with: "Catch Up" button (calls `POST /sync/catch-up`), date range picker (two date inputs) with "Sync" button (calls `POST /sync/date-range`), "Retry Failed" buttons per stage showing failed count from pipeline stats (calls `POST /pipeline/retry-failed`), "Refresh arXiv Counts" button (calls `POST /arxiv/refresh-counts`), disable all controls while a sync is in progress (FR-011), embed `SyncProgress` component when active
- [X] T025 [US3] Wire heatmap click-to-sync in frontend/src/components/knowledge/kb-dashboard.tsx — when heatmap cell is clicked, populate sync panel date range with that week's start/end dates, scroll to or highlight sync panel, user confirms to start
- [X] T026 [US3] Integrate sync panel into `kb-dashboard.tsx` in frontend/src/components/knowledge/kb-dashboard.tsx — add sync panel section, wire state between heatmap clicks and sync date range, invalidate heatmap and pipeline queries on sync completion

**Checkpoint**: Full sync workflow operational — click heatmap cell → sync → see updated data

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Cleanup and edge case handling

- [X] T027 [P] Remove old `pipeline-stats.tsx` and `ingestion-form.tsx` from frontend/src/components/knowledge/ — delete files, remove imports from kb-dashboard.tsx
- [X] T028 [P] Handle edge case: papers with missing published_date in frontend/src/components/knowledge/pipeline-overview.tsx — show note about N papers excluded from heatmap (count from stats where published_date is null)
- [X] T029 Add Vite proxy entries for new backend routes `/sync/*` and `/arxiv/*` in frontend/vite.config.ts
- [X] T030 Validate full quickstart.md scenarios end-to-end (manual walkthrough of all 6 scenarios)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — can start immediately
- **Foundational (Phase 2)**: Depends on Phase 1 (DB queries/table). BLOCKS all frontend work
- **US1 (Phase 3)**: Depends on T006 (enhanced /stats). Can start as soon as T006 is done
- **US2 (Phase 4)**: Depends on T007 (heatmap endpoint). Can start as soon as T007 is done
- **US3 (Phase 5)**: Depends on T009, T010, T011, T014 (sync endpoints) and US2 (heatmap click). Recommended after US2
- **Polish (Phase 6)**: After all user stories complete

### User Story Dependencies

- **US1 (P1)**: Independent — only needs enhanced `/stats`
- **US2 (P2)**: Independent — only needs `/stats/heatmap`
- **US3 (P3)**: Depends on US2 for heatmap click-to-sync interaction. Sync endpoints are independent of US1/US2

### Parallel Opportunities

- T004 + T005: Different files (database.py vs api.ts)
- T008 + T011 + T012 + T013 + T015: All different files
- T016 + T019: Different hooks, can start once their respective endpoints are ready
- T020 + T021 + T023: Different component files
- T027 + T028: Different files

---

## Parallel Example: Phase 2 Backend

```bash
# These can all run in parallel (different files):
Task: "Add fetch_date_range() to src/collectors/arxiv_fetcher.py"         # T008
Task: "Implement POST /pipeline/retry-failed in src/api/main.py"          # T011
Task: "Add reset_failed_papers() to src/storage/database.py"              # T012
Task: "Create OAI-PMH fetcher in src/collectors/oai_pmh_fetcher.py"       # T013
Task: "Implement GET /arxiv/counts-status in src/api/main.py"             # T015
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup (T001-T005)
2. Complete T006 from Phase 2 (enhance /stats)
3. Complete Phase 3: US1 (T016-T018)
4. **STOP and VALIDATE**: Pipeline dashboard shows correct counts
5. Deploy/demo — users already get precise pipeline visibility

### Incremental Delivery

1. Setup + Foundational → All backend ready
2. Add US1 → Pipeline dashboard live (MVP!)
3. Add US2 → Heatmap visualization live
4. Add US3 → Full sync management live
5. Polish → Cleanup old components, edge cases

---

## Notes

- [P] tasks = different files, no dependencies
- [Story] label maps task to specific user story
- Backend (Phase 2) is the heaviest phase — most new endpoints and the OAI-PMH fetcher
- Frontend phases are lighter — mostly React components consuming the backend
- The OAI-PMH fetcher (T013) is the most complex single task due to pagination/resumption tokens
- Existing `/pipeline/{id}/status` polling reused for sync progress (no new WS needed)
