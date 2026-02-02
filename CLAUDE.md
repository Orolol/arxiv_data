# arxiv_data Development Guidelines

Auto-generated from all feature plans. Last updated: 2026-01-31

## Active Technologies
- Python >=3.10 + FastAPI, Jinja2, HTMX (already in project) (003-kg-ui)
- SQLite + LanceDB (existing, read-only access from UI) (003-kg-ui)
- Python >=3.10 + FastAPI, litellm, instructor, Pydantic, Jinja2, HTMX (all existing) (005-research-orchestrator)
- SQLite (existing, add orchestrator_sessions + chat_messages tables) (005-research-orchestrator)
- TypeScript 5.x, Python 3.10+ (backend, unchanged) + React 19, Vite, shadcn/ui (Radix + Tailwind CSS 4), TanStack Query, TanStack Router, zustand (lightweight state), native WebSocket (006-react-research-ui)
- N/A (frontend only — backend uses SQLite + LanceDB, unchanged) (006-react-research-ui)
- Python >=3.10 (backend), TypeScript 5.x (frontend) + FastAPI, SQLite, React 19, shadcn/ui, TanStack Query, Vite 6 (007-kb-sync-dashboard)
- SQLite (existing) + new `arxiv_weekly_counts` table for OAI-PMH cache (007-kb-sync-dashboard)
- Python 3.12+ (backend), TypeScript 5.x (frontend) + FastAPI, SQLite, React 19, shadcn/ui (Radix + Tailwind CSS 4), TanStack Query, Lucide React, framer-motion (animations), @dnd-kit (drag-and-drop) (008-job-tracking-ui)
- SQLite — new `jobs` and `job_operations` tables for persistent history (008-job-tracking-ui)

- Python >=3.10 + FastAPI, LanceDB, sentence-transformers (Qwen3-Embedding-0.6B), Docling, Typer, Rich, Jinja2, HTMX, structlog (001-ai-research-workspace)

## Project Structure

```text
src/
tests/
```

## Commands

cd src [ONLY COMMANDS FOR ACTIVE TECHNOLOGIES][ONLY COMMANDS FOR ACTIVE TECHNOLOGIES] pytest [ONLY COMMANDS FOR ACTIVE TECHNOLOGIES][ONLY COMMANDS FOR ACTIVE TECHNOLOGIES] ruff check .

## Code Style

Python >=3.10: Follow standard conventions

## Recent Changes
- 008-job-tracking-ui: Added Python 3.12+ (backend), TypeScript 5.x (frontend) + FastAPI, SQLite, React 19, shadcn/ui (Radix + Tailwind CSS 4), TanStack Query, Lucide React, framer-motion (animations), @dnd-kit (drag-and-drop)
- 007-kb-sync-dashboard: Added Python >=3.10 (backend), TypeScript 5.x (frontend) + FastAPI, SQLite, React 19, shadcn/ui, TanStack Query, Vite 6
- 006-react-research-ui: Added TypeScript 5.x, Python 3.10+ (backend, unchanged) + React 19, Vite, shadcn/ui (Radix + Tailwind CSS 4), TanStack Query, TanStack Router, zustand (lightweight state), native WebSocket


<!-- MANUAL ADDITIONS START -->
<!-- MANUAL ADDITIONS END -->
