# Quickstart: Job Tracking & Management UI

## Prerequisites

- Python 3.12+, Node 20+, uv, pnpm
- Existing arxiv_data project running

## Backend Setup

```bash
# Install new dependencies (if any added)
cd /home/orolol/workspace/arxiv_data
uv sync

# Run backend
uvicorn src.api.main:app --reload --port 8000
```

## Frontend Setup

```bash
cd frontend

# Install new dependencies
pnpm add framer-motion @dnd-kit/core @dnd-kit/sortable @dnd-kit/utilities

# Run dev server
pnpm dev
```

## Verification

1. Open the KB Dashboard in browser
2. The sync-panel should be replaced by the new job tracker
3. Start any pipeline operation — should see a job card with live progress
4. Test pause/resume on a running job
5. Queue a second job while one is running — should appear in queue
6. Check job history after completion

## Key Files Changed

### Backend
- `src/services/pipeline_service.py` — Pause/resume/cancel via threading.Event
- `src/services/job_queue.py` — NEW: Sequential job queue manager
- `src/models/job.py` — NEW: Job/Operation Pydantic models
- `src/api/main.py` — New /jobs/* endpoints
- `src/storage/database.py` — New jobs + job_operations tables

### Frontend
- `frontend/src/components/knowledge/job-tracker/` — NEW: All job tracker components
- `frontend/src/hooks/use-jobs.ts` — NEW: Job polling hook
- `frontend/src/lib/time-estimate.ts` — NEW: EWMA calculator
- `frontend/src/types/api.ts` — Extended with Job types
- `frontend/src/components/knowledge/kb-dashboard.tsx` — Updated imports

## API Quick Reference

```bash
# List jobs
curl http://localhost:8000/jobs

# Create job
curl -X POST http://localhost:8000/jobs \
  -H "Content-Type: application/json" \
  -d '{"operations": ["extract"], "config": {"batch_size": 500}}'

# Pause
curl -X POST http://localhost:8000/jobs/{id}/pause

# Resume
curl -X POST http://localhost:8000/jobs/{id}/resume

# Cancel
curl -X POST http://localhost:8000/jobs/{id}/cancel

# Reorder queue
curl -X PUT http://localhost:8000/jobs/queue/reorder \
  -H "Content-Type: application/json" \
  -d '{"job_ids": ["id3", "id1", "id2"]}'
```
