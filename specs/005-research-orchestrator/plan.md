# Implementation Plan: Research Orchestrator

**Branch**: `005-research-orchestrator` | **Date**: 2026-02-01 | **Spec**: [spec.md](spec.md)

## Summary

Build a research orchestrator — a singleton master agent that decomposes high-level research goals into sub-topics, spawns and monitors multiple research agents, provides a conversational chat interface, supports fleet control (pause/resume/stop), and synthesizes cross-agent findings. Uses an event-driven architecture: the orchestrator LLM activates on user messages, agent status changes, or periodic ticks.

## Technical Context

**Language/Version**: Python >=3.10
**Primary Dependencies**: FastAPI, litellm, instructor, Pydantic, Jinja2, HTMX (all existing)
**Storage**: SQLite (existing, add orchestrator_sessions + chat_messages tables)
**Testing**: pytest
**Target Platform**: Linux server
**Project Type**: Single project (existing structure)
**Constraints**: SQLite WAL for concurrency, windowed LLM context (last N messages + rolling summary)

## Constitution Check

No project-specific constitution defined (template only). No gates to enforce.

## Project Structure

### Documentation (this feature)

```text
specs/005-research-orchestrator/
├── plan.md              # This file
├── spec.md              # Feature specification
├── research.md          # Research decisions
├── data-model.md        # New entities
├── quickstart.md        # Usage guide
├── contracts/
│   └── api-endpoints.md # API/MCP/CLI/UI contracts
└── checklists/
    └── requirements.md  # Quality checklist
```

### Source Code

```text
src/
├── models/
│   └── orchestrator_models.py   # NEW: Pydantic models (OrchestratorResponse, SubTopic, ResearchPlan, etc.)
├── services/
│   ├── orchestrator_service.py  # NEW: Session CRUD, chat storage, fleet control
│   ├── orchestrator_loop.py     # NEW: Event-driven orchestrator logic (LLM interaction, agent spawning, synthesis)
│   ├── agent_service.py         # MODIFY: add orchestrator_session_id support
│   ├── agent_loop.py            # EXISTING: used as-is
│   ├── research_service.py      # EXISTING: used for synthesis posting
│   └── llm_provider.py          # EXISTING: used for structured generation
├── cli/
│   └── orchestrator.py          # NEW: Typer CLI (chat send, chat history, status, pause/resume/stop, sessions)
├── api/
│   └── main.py                  # MODIFY: add /orchestrator/* endpoints
├── mcp/
│   └── server.py                # MODIFY: add 5 orchestrator MCP tools
├── ui/
│   ├── routes.py                # MODIFY: add /ui/orchestrator routes
│   └── templates/
│       ├── orchestrator/
│       │   └── chat.html        # NEW: Main orchestrator chat page
│       └── partials/
│           ├── orchestrator_chat.html    # NEW: HTMX partial for chat messages
│           └── orchestrator_agents.html  # NEW: HTMX partial for agent status sidebar
└── storage/
    └── database.py              # MODIFY: add orchestrator_sessions, chat_messages tables
```

**Structure Decision**: Follows the same pattern as 004-research-agents — new models file, two service files (CRUD + logic), extensions to existing API/MCP/CLI/UI.

## Architecture Overview

### Event-Driven Orchestrator

The orchestrator is NOT a persistent loop. It activates on three event types:

1. **User message** → API endpoint receives message, calls orchestrator LLM, returns response
2. **Agent status change** → Background polling task (every 30-60s) checks agent_runs for status changes, triggers orchestrator evaluation if changes detected
3. **Periodic tick** → Same polling task, on timer, allows orchestrator to proactively check progress

### Orchestrator LLM Interaction

Each activation:
1. Build context: system prompt + research plan + agent statuses + recent chat + context summary
2. Call `LLMProvider.generate_structured()` with `OrchestratorResponse` model
3. `OrchestratorResponse` contains: `chat_message` (text to show user), `actions` (list of tool calls: spawn_agent, stop_agent, update_plan, synthesize)
4. Execute actions, store chat messages, return response

### Context Window Management

- All messages stored in `chat_messages` table permanently
- When message count > 20: generate rolling summary via LLM, store in `orchestrator_sessions.context_summary`
- LLM receives: system prompt + plan + summary + last 10 messages

## Complexity Tracking

No constitution violations to justify.
