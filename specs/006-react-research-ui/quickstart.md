# Quickstart: React Research UI

**Date**: 2026-02-02 | **Feature**: 006-react-research-ui

## Prerequisites

- Node.js 20+ and npm/pnpm
- Python 3.10+ with the existing backend dependencies installed
- Running backend: `uvicorn src.api.main:app --port 8000`

## Setup

```bash
# From repo root
cd frontend

# Install dependencies
pnpm install

# Start dev server (proxies /api/* and /ws/* to localhost:8000)
pnpm dev
```

The app is available at `http://localhost:5173`. The Vite dev server proxies API requests to the FastAPI backend on port 8000.

## Production Build

```bash
cd frontend
pnpm build
```

Output goes to `frontend/dist/`. The FastAPI backend can serve this as static files by mounting the directory.

## Key Development Commands

```bash
pnpm dev          # Start dev server with HMR
pnpm build        # Production build
pnpm preview      # Preview production build locally
pnpm lint         # Run ESLint
pnpm type-check   # Run TypeScript compiler check
```

## Adding shadcn/ui Components

```bash
# From frontend/
npx shadcn@latest add button
npx shadcn@latest add card
npx shadcn@latest add input
npx shadcn@latest add dialog
# etc.
```

## Architecture Overview

```
Browser ──HTTP──→ Vite (dev) ──proxy──→ FastAPI :8000
        ──WS───→ Vite (dev) ──proxy──→ FastAPI :8000/ws/*
```

In production:
```
Browser ──HTTP──→ FastAPI :8000 (serves static + API)
        ──WS───→ FastAPI :8000/ws/*
```

## Project Conventions

- Pages in `src/pages/` — one per route
- Reusable components in `src/components/` grouped by feature
- All API calls through `src/lib/api.ts`
- WebSocket through `src/hooks/use-websocket.ts`
- Server state via TanStack Query, client state via zustand
- shadcn/ui components in `src/components/ui/`
