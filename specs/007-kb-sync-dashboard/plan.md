# Implementation Plan: Knowledge Base Sync Dashboard

**Branch**: `007-kb-sync-dashboard` | **Date**: 2026-02-02 | **Spec**: [spec.md](./spec.md)
**Input**: Feature specification from `/specs/007-kb-sync-dashboard/spec.md`

## Summary

Replace the current basic KB page with a comprehensive dashboard featuring: (1) a precise pipeline status view showing paper counts per stage and status, (2) a GitHub-style weekly heatmap for temporal coverage visualization with arXiv OAI-PMH comparison data, and (3) interactive sync management with click-to-sync from heatmap cells. Backend additions include new aggregation endpoints, OAI-PMH fetcher, and date-range sync support.

## Technical Context

**Language/Version**: Python >=3.10 (backend), TypeScript 5.x (frontend)
**Primary Dependencies**: FastAPI, SQLite, React 19, shadcn/ui, TanStack Query, Vite 6
**Storage**: SQLite (existing) + new `arxiv_weekly_counts` table for OAI-PMH cache
**Testing**: Manual verification against database state
**Target Platform**: Linux server, modern browsers
**Project Type**: Web application (Python backend + React frontend)
**Performance Goals**: Heatmap renders <1s for 10 years of data (~520 cells/year)
**Constraints**: Single-user, local-first, no auth
**Scale/Scope**: Up to ~100k papers, 10+ years of weekly data

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

Constitution is not configured (template only). No gates to enforce. Proceeding.

## Project Structure

### Documentation (this feature)

```text
specs/007-kb-sync-dashboard/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── api-endpoints.md
│   └── websocket-protocol.md
└── tasks.md
```

### Source Code (repository root)

```text
src/
├── api/main.py                          # New endpoints: /stats/heatmap, /stats/pipeline, /sync/*, /arxiv/counts
├── collectors/arxiv_fetcher.py          # Add fetch_date_range() method
├── collectors/oai_pmh_fetcher.py        # NEW: OAI-PMH bulk count fetcher
├── storage/database.py                  # New table: arxiv_weekly_counts, new queries

frontend/src/
├── components/knowledge/
│   ├── kb-dashboard.tsx                 # Redesigned layout
│   ├── pipeline-overview.tsx            # NEW: detailed pipeline status (replaces pipeline-stats.tsx)
│   ├── paper-heatmap.tsx                # NEW: GitHub-style heatmap component
│   ├── heatmap-tooltip.tsx              # NEW: tooltip with counts + arXiv comparison
│   ├── sync-panel.tsx                   # NEW: sync management (replaces ingestion-form.tsx)
│   ├── sync-progress.tsx                # NEW: sync progress indicator
│   ├── paper-list.tsx                   # Existing, minor updates
│   └── paper-status.tsx                 # Existing, unchanged
├── hooks/
│   ├── use-pipeline.ts                  # Updated to use new endpoints
│   └── use-heatmap.ts                   # NEW: heatmap data hook
└── types/
    └── api.ts                           # Updated types
```

**Structure Decision**: Web application pattern. Backend in `src/`, frontend in `frontend/src/`. Follows existing project structure from feature 006.
