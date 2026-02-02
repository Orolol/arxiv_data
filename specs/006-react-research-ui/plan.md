# Implementation Plan: React Research UI

**Branch**: `006-react-research-ui` | **Date**: 2026-02-02 | **Spec**: [spec.md](./spec.md)
**Input**: Feature specification from `/specs/006-react-research-ui/spec.md`

## Summary

Replace the existing Jinja2 + HTMX UI with a modern React single-page application using shadcn/ui components. The app has three main areas: (1) a research chat workspace with real-time agent activity visibility via WebSocket, (2) a knowledge base management dashboard for ingestion pipeline monitoring, and (3) a configuration panel for the three LLM roles. The existing FastAPI backend with 50+ REST endpoints and WebSocket support remains unchanged — the React frontend consumes these APIs directly.

## Technical Context

**Language/Version**: TypeScript 5.x, Python 3.10+ (backend, unchanged)
**Primary Dependencies**: React 19, Vite, shadcn/ui (Radix + Tailwind CSS 4), TanStack Query, TanStack Router, zustand (lightweight state), native WebSocket
**Storage**: N/A (frontend only — backend uses SQLite + LanceDB, unchanged)
**Testing**: Vitest + React Testing Library
**Target Platform**: Modern browsers (Chrome, Firefox, Safari, Edge — latest 2 versions)
**Project Type**: Web application (frontend SPA + existing backend)
**Performance Goals**: Sub-1s view transitions, sub-1s WebSocket event propagation to UI, smooth streaming of chat responses
**Constraints**: Single-user application, no auth needed. Must work with existing FastAPI backend without backend modifications for core functionality.
**Scale/Scope**: ~15-20 React components, 3 main views, 1 WebSocket connection

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

Constitution is not configured (template only). No gates to enforce. Proceeding.

## Project Structure

### Documentation (this feature)

```text
specs/006-react-research-ui/
├── plan.md              # This file
├── research.md          # Phase 0 output
├── data-model.md        # Phase 1 output
├── quickstart.md        # Phase 1 output
├── contracts/           # Phase 1 output
│   ├── websocket-protocol.md
│   └── api-mapping.md
└── tasks.md             # Phase 2 output (/speckit.tasks)
```

### Source Code (repository root)

```text
frontend/
├── index.html
├── package.json
├── tsconfig.json
├── vite.config.ts
├── tailwind.config.ts
├── components.json          # shadcn/ui config
├── public/
├── src/
│   ├── main.tsx
│   ├── app.tsx              # Root layout + router
│   ├── globals.css          # Tailwind base + shadcn theme
│   ├── lib/
│   │   ├── api.ts           # Fetch wrapper for backend REST
│   │   ├── ws.ts            # WebSocket client (connect, reconnect, parse)
│   │   └── utils.ts         # shadcn cn() + helpers
│   ├── hooks/
│   │   ├── use-websocket.ts # WebSocket hook with auto-reconnect
│   │   ├── use-orchestrator.ts  # Orchestrator chat state
│   │   └── use-pipeline.ts  # Pipeline status polling/ws
│   ├── stores/
│   │   └── session-store.ts # Zustand store for active session + navigation state
│   ├── components/
│   │   ├── ui/              # shadcn/ui primitives (button, card, input, etc.)
│   │   ├── layout/
│   │   │   ├── app-shell.tsx    # Sidebar + main content area
│   │   │   ├── sidebar.tsx      # Navigation sidebar
│   │   │   └── header.tsx       # Top bar with session info
│   │   ├── chat/
│   │   │   ├── chat-view.tsx        # Main chat + agent panel layout
│   │   │   ├── message-list.tsx     # Scrollable message history
│   │   │   ├── message-bubble.tsx   # Single message with citations
│   │   │   ├── chat-input.tsx       # Input area with send
│   │   │   ├── agent-panel.tsx      # Side panel showing agent activity
│   │   │   ├── agent-card.tsx       # Single agent status card
│   │   │   └── session-list.tsx     # Session sidebar/drawer
│   │   ├── knowledge/
│   │   │   ├── kb-dashboard.tsx     # Pipeline stats overview
│   │   │   ├── pipeline-stats.tsx   # Stage counters (extract/embed/kg)
│   │   │   ├── ingestion-form.tsx   # Start new ingestion job
│   │   │   ├── paper-list.tsx       # Papers with status
│   │   │   └── paper-status.tsx     # Individual paper pipeline state
│   │   └── config/
│   │       ├── config-view.tsx      # Configuration page
│   │       ├── llm-config-card.tsx  # Single LLM role config
│   │       └── settings-form.tsx    # General settings
│   ├── pages/
│   │   ├── research.tsx     # Research chat page
│   │   ├── knowledge.tsx    # Knowledge base page
│   │   └── settings.tsx     # Configuration page
│   └── types/
│       ├── api.ts           # Response types matching backend schemas
│       └── ws.ts            # WebSocket message types

src/                         # Existing backend (unchanged)
├── api/main.py
├── ...
```

**Structure Decision**: Web application with separate `frontend/` directory for the React SPA. The existing `src/` Python backend is untouched. The backend serves the built React app as static files (or runs separately in dev via Vite proxy).

## Complexity Tracking

No constitution violations to justify.
