# Research: React Research UI

**Date**: 2026-02-02 | **Feature**: 006-react-research-ui

## R1: React Framework & Build Tool

**Decision**: React 19 + Vite 6 + TypeScript 5.x
**Rationale**: Vite provides fast HMR and build times. React 19 is stable and widely supported. TypeScript adds type safety critical for complex state management (agent status, chat messages, pipeline stages).
**Alternatives considered**:
- Next.js — Unnecessary SSR complexity for a single-user local app
- Remix — Same SSR overhead, no benefit here
- Svelte/SvelteKit — Smaller ecosystem for component libraries like shadcn

## R2: Component Library

**Decision**: shadcn/ui (Radix primitives + Tailwind CSS 4)
**Rationale**: User explicitly requested shadcn. Provides accessible, unstyled primitives that can be customized for a sober, elegant aesthetic. Components are copied into the project (not a dependency), giving full control.
**Alternatives considered**:
- Material UI — Too opinionated, not sober enough
- Ant Design — Heavy, enterprise-focused aesthetic
- Headless UI — Less complete than Radix

## R3: State Management

**Decision**: TanStack Query for server state + zustand for client state
**Rationale**: TanStack Query handles caching, refetching, and optimistic updates for API data. Zustand is minimal (~1KB) for UI state (active session, sidebar open, etc.). No need for Redux-level complexity in a single-user app.
**Alternatives considered**:
- Redux Toolkit — Overkill for this scope
- Jotai — Good but zustand has simpler API for stores
- React Context alone — Insufficient for complex cache invalidation

## R4: Real-Time Communication

**Decision**: Native WebSocket with custom hook + auto-reconnect
**Rationale**: The backend already exposes WebSocket endpoints for orchestrator chat. A thin custom hook handles connection lifecycle, reconnection with exponential backoff, and message parsing. No need for Socket.IO (backend doesn't use it).
**Alternatives considered**:
- Socket.IO client — Backend uses native WebSocket, not Socket.IO
- Server-Sent Events — Not bidirectional; chat needs send+receive
- Polling — User explicitly asked to avoid polling; WebSocket is already supported

## R5: Routing

**Decision**: TanStack Router
**Rationale**: Type-safe routing that integrates well with TanStack Query for data preloading. Three simple routes (`/`, `/knowledge`, `/settings`) with the chat view as default.
**Alternatives considered**:
- React Router v7 — Works fine but less type-safe
- wouter — Too minimal, no preloading support

## R6: Backend Integration Strategy

**Decision**: Consume existing FastAPI endpoints as-is. Add a Vite dev proxy to forward `/api/*` and `/ws/*` to the backend. In production, FastAPI serves the built `frontend/dist/` as static files.
**Rationale**: The backend already has all needed endpoints (50+ REST, WebSocket for orchestrator). No backend changes needed for core functionality. The existing HTMX UI routes in `src/ui/routes.py` remain but become unused once the React frontend is deployed.
**Alternatives considered**:
- Separate deployment (CORS) — Adds complexity for a single-user app
- Backend API changes — Unnecessary, current API surface is sufficient

## R7: WebSocket Protocol for Agent Activity

**Decision**: Extend the existing orchestrator WebSocket to push agent status updates. The backend `orchestrator_loop.py` already manages agent lifecycle — it needs to emit events when agents are spawned, progressing, and completing. The frontend subscribes to these events on the session's WebSocket.
**Rationale**: The orchestrator already tracks agent status internally. Exposing this over the existing WebSocket channel avoids new endpoints. Message types: `agent_spawned`, `agent_progress`, `agent_complete`, `agent_failed`, `orchestrator_response`, `orchestrator_thinking`.
**Alternatives considered**:
- Separate WebSocket per agent — Overengineered for single-user
- Polling agent status — User explicitly wants to avoid polling

## R8: Pipeline Status Updates

**Decision**: Use polling via TanStack Query with short interval (2s) for pipeline dashboard. Optionally extend WebSocket for pipeline events as a follow-up.
**Rationale**: Pipeline operations are less latency-sensitive than chat. TanStack Query's `refetchInterval` provides simple real-time-enough updates. The backend already has `GET /pipeline/{id}/status` and `GET /metrics` endpoints.
**Alternatives considered**:
- WebSocket for pipeline — Can be added later but not essential for MVP
- SSE — Backend doesn't support it currently

## R9: Chat Message Streaming

**Decision**: Use WebSocket for streaming orchestrator responses token-by-token or chunk-by-chunk.
**Rationale**: The existing WebSocket endpoint for orchestrator chat already supports streaming responses. The frontend accumulates chunks and renders progressively using React state updates.
**Alternatives considered**:
- SSE — Not supported by backend
- Fetch streaming — WebSocket already available and bidirectional
