# API Contracts: Agent Runs

**Date**: 2026-02-01
**Feature**: 004-research-agents

## REST Endpoints

### POST /agents/runs
Start a new agent run.

**Request body**:
```json
{
  "agent_id": "researcher-01",
  "directive": "Investigate sparse attention mechanisms and identify promising directions",
  "step_budget": 20,
  "token_budget": 100000,
  "config": {
    "model": "gpt-4o-mini",
    "similarity_threshold": 0.85,
    "exploration_breadth": 3,
    "focus_areas": ["efficiency", "long-context"]
  }
}
```

**Response** (201):
```json
{
  "id": "run-uuid",
  "agent_id": "researcher-01",
  "directive": "...",
  "status": "pending",
  "step_budget": 20,
  "token_budget": 100000,
  "created_at": "2026-02-01T12:00:00Z"
}
```

### GET /agents/runs
List agent runs with optional filters.

**Query params**: `agent_id`, `status`, `limit` (default 20), `offset` (default 0)

**Response** (200):
```json
{
  "runs": [...],
  "total": 42
}
```

### GET /agents/runs/{run_id}
Get detailed run status including step log.

**Response** (200):
```json
{
  "run": { "id": "...", "status": "running", "steps_taken": 5, "tokens_used": 23400, ... },
  "log": [
    { "step_number": 1, "phase": "observe", "action_type": "kb_search", "output_summary": "Found 12 papers on sparse attention", ... },
    ...
  ]
}
```

### POST /agents/runs/{run_id}/stop
Stop a running agent.

**Response** (200):
```json
{
  "id": "run-uuid",
  "status": "stopped",
  "steps_taken": 7,
  "summary": "..."
}
```

## MCP Tools

### `start_agent_run`
Start a new autonomous research agent run.
- **Params**: agent_id (str), directive (str), step_budget? (int, default 20), token_budget? (int, default 100000), config? (str, JSON)
- **Returns**: Run ID and status

### `stop_agent_run`
Stop a running agent.
- **Params**: run_id (str)
- **Returns**: Final status and summary

### `get_agent_run_status`
Get current status of an agent run.
- **Params**: run_id (str)
- **Returns**: Run details with step log

### `list_agent_runs`
List agent runs.
- **Params**: agent_id? (str), status? (str), limit? (int)
- **Returns**: Formatted list of runs

## CLI Commands

### `python -m src.cli.agents run`
Start an agent run interactively.
- `--agent-id`: Agent identifier (required)
- `--directive`: Research directive (required)
- `--step-budget`: Max steps (default 20)
- `--token-budget`: Max tokens (default 100000)
- `--model`: LLM model override
- `--wait`: Block until run completes

### `python -m src.cli.agents list`
List agent runs.
- `--status`: Filter by status
- `--agent-id`: Filter by agent

### `python -m src.cli.agents status <run_id>`
Show detailed run status.

### `python -m src.cli.agents stop <run_id>`
Stop a running agent.
