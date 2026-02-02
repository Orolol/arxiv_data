# API Mapping: React Frontend → FastAPI Backend

**Date**: 2026-02-02 | **Feature**: 006-react-research-ui

This document maps each frontend feature to the existing backend endpoints it consumes. No new backend endpoints are required for core functionality.

## Research Chat View

| Frontend Action | Method | Endpoint | Notes |
|----------------|--------|----------|-------|
| List sessions | GET | `/orchestrator/sessions` | Returns list of sessions |
| Create session | POST | `/orchestrator/sessions` | Body: `{ goal, max_agents }` |
| Get session detail | GET | `/orchestrator/sessions/{id}` | Includes assigned agents |
| Get chat history | GET | `/orchestrator/sessions/{id}/chat` | Returns message list |
| Send message | POST | `/orchestrator/sessions/{id}/chat` | Body: `{ message }`, triggers agent spawning |
| Synthesize findings | POST | `/orchestrator/sessions/{id}/synthesize` | Aggregates agent results |
| Pause all agents | POST | `/orchestrator/sessions/{id}/pause-all` | |
| Resume all agents | POST | `/orchestrator/sessions/{id}/resume-all` | |
| Stop all agents | POST | `/orchestrator/sessions/{id}/stop-all` | |
| Real-time updates | WS | `/ws/orchestrator/{session_id}` | Agent status + response streaming |

## Knowledge Base View

| Frontend Action | Method | Endpoint | Notes |
|----------------|--------|----------|-------|
| Get KB stats | GET | `/stats` | Paper counts, categories |
| Get pipeline metrics | GET | `/metrics` | Queue depths, processing rates |
| List papers | POST | `/papers/filter` | With status filters |
| Get paper detail | GET | `/papers/{paper_id}` | Metadata + status |
| Start pipeline | POST | `/pipeline/run` | Body: `{ stages: [...] }` |
| Get pipeline status | GET | `/pipeline/{id}/status` | Progress tracking |
| Get recent papers | GET | `/recent` | Latest additions |
| Get activity log | GET | `/activity` | Recent system events |

## Configuration View

| Frontend Action | Method | Endpoint | Notes |
|----------------|--------|----------|-------|
| Get current config | GET | `/config` | **NEW** — needs backend endpoint |
| Update config | PUT | `/config` | **NEW** — needs backend endpoint |
| Validate config | POST | `/config/validate` | **NEW** — needs backend endpoint |

> **Note**: The configuration endpoints don't exist yet in the backend. Currently, config is loaded from environment variables via `config/settings.py`. A thin API layer is needed to expose and update these settings. This is the only backend addition required.

## Backend Additions Required

### 1. Configuration API (minimal)

Three new endpoints in `src/api/main.py`:

```
GET  /config          → Returns current settings as AppConfig
PUT  /config          → Updates settings, validates, persists
POST /config/validate → Validates proposed config without applying
```

### 2. WebSocket Agent Events (enhancement)

The existing WebSocket at `/ws/orchestrator/{session_id}` needs to emit agent lifecycle events. The orchestrator loop already tracks this state — it just needs to push events to connected WebSocket clients.

New message types to add to the WebSocket protocol:
- `agent_spawned` — When orchestrator creates a new agent
- `agent_progress` — When agent completes a step
- `agent_complete` — When agent finishes
- `agent_failed` — When agent errors
