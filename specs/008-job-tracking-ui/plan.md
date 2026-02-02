# Implementation Plan: Job Tracking & Management UI

**Branch**: `008-job-tracking-ui` | **Date**: 2026-02-02 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/008-job-tracking-ui/spec.md`

## Summary

Replace the existing sync-panel in the KB dashboard with a polished job tracking & management UI. This requires backend changes to support pause/resume/cancel, job queueing, persistent job history, and throughput metrics — plus a complete frontend rewrite of the sync panel as a rich job dashboard with real-time progress, time estimation, animations, and drag-to-reorder queue.

## Technical Context

**Language/Version**: Python 3.12+ (backend), TypeScript 5.x (frontend)
**Primary Dependencies**: FastAPI, SQLite, React 19, shadcn/ui (Radix + Tailwind CSS 4), TanStack Query, Lucide React, framer-motion (animations), @dnd-kit (drag-and-drop)
**Storage**: SQLite — new `jobs` and `job_operations` tables for persistent history
**Testing**: pytest (backend), vitest (frontend)
**Target Platform**: Web (desktop-first, responsive ≥768px), dark-mode-first
**Project Type**: Web application (backend + frontend)
**Performance Goals**: UI updates within 2s, smooth 60fps animations, time estimates within 20% after 10% completion
**Constraints**: Single-user (no multi-client sync needed), sequential job execution only, polling-based (2s interval)
**Scale/Scope**: ~5-10 concurrent tracked jobs max, 30-day history retention

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

Constitution is not configured (template only). No gates to enforce. Proceeding.

## Project Structure

### Documentation (this feature)

```text
specs/008-job-tracking-ui/
├── plan.md              # This file
├── research.md          # Phase 0 output
├── data-model.md        # Phase 1 output
├── quickstart.md        # Phase 1 output
├── contracts/           # Phase 1 output
│   └── api.yaml         # OpenAPI contract for new/modified endpoints
└── tasks.md             # Phase 2 output (/speckit.tasks)
```

### Source Code (repository root)

```text
src/
├── api/main.py                          # Add pause/resume/cancel/queue endpoints
├── services/pipeline_service.py         # Add pause/resume/cancel signals, job queue, throughput tracking
├── services/job_queue.py                # NEW: Job queue manager
├── models/job.py                        # NEW: Job/Operation Pydantic models
└── storage/database.py                  # Add jobs + job_operations tables

frontend/src/
├── components/knowledge/
│   ├── kb-dashboard.tsx                 # Update to use new job tracker
│   ├── job-tracker/                     # NEW: Job tracker component directory
│   │   ├── job-tracker.tsx              # Main component (replaces sync-panel)
│   │   ├── job-card.tsx                 # Individual job card with progress
│   │   ├── job-queue.tsx                # Queued jobs with drag-to-reorder
│   │   ├── job-history.tsx              # History view with filters
│   │   ├── job-actions.tsx              # Start job form (batch size, operation selection)
│   │   ├── operation-progress.tsx       # Per-operation progress bar
│   │   ├── time-estimate.tsx            # ETA display component
│   │   └── connection-status.tsx        # Backend connectivity indicator
│   ├── sync-panel.tsx                   # DEPRECATED (replaced by job-tracker)
│   └── sync-progress.tsx               # DEPRECATED (replaced by job-card)
├── hooks/
│   ├── use-jobs.ts                      # NEW: Job tracking hook (replaces use-pipeline for jobs)
│   └── use-pipeline.ts                  # Keep for stats only
├── lib/
│   └── time-estimate.ts                 # NEW: Weighted moving average ETA calculator
└── types/
    └── api.ts                           # Extend with new Job types

tests/
├── unit/
│   ├── test_job_queue.py                # Queue ordering, add/remove/reorder
│   └── test_time_estimate.py            # ETA calculation accuracy
└── integration/
    └── test_pipeline_pause_resume.py    # Pause/resume/cancel lifecycle
```

**Structure Decision**: Web application structure (existing). Backend changes in `src/`, frontend in `frontend/src/`. New job tracker components grouped under `job-tracker/` directory.

## Complexity Tracking

No constitution violations to justify.
