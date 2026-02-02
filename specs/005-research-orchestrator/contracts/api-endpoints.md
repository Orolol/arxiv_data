# API Contracts: Research Orchestrator

## REST API Endpoints

### Sessions

#### POST /orchestrator/sessions
Create a new orchestrator session.

**Request body**:
```json
{
  "research_goal": "Explore MoE architectures...",
  "global_token_budget": 200000,
  "global_step_budget": 50
}
```

**Response** (201):
```json
{
  "id": "osess_abc123def456",
  "status": "active",
  "research_goal": "Explore MoE architectures...",
  "created_at": "2026-02-01T12:00:00"
}
```

#### GET /orchestrator/sessions
List orchestrator sessions.

**Query params**: `status` (optional filter)

**Response** (200):
```json
{
  "sessions": [...],
  "total": 3
}
```

#### GET /orchestrator/sessions/{session_id}
Get session details including plan, budget status, and agent summary.

**Response** (200):
```json
{
  "session": {
    "id": "osess_abc123def456",
    "status": "active",
    "research_goal": "...",
    "research_plan": { "sub_topics": [...] },
    "global_token_budget": 200000,
    "total_tokens_used": 85000,
    "agent_run_ids": ["arun_1", "arun_2"],
    "created_at": "...",
    "updated_at": "..."
  },
  "agents": [
    { "id": "arun_1", "status": "running", "steps_taken": 3, "tokens_used": 42000, "directive": "..." }
  ]
}
```

### Chat

#### POST /orchestrator/sessions/{session_id}/chat
Send a message to the orchestrator.

**Request body**:
```json
{
  "message": "Focus more on routing mechanisms"
}
```

**Response** (200):
```json
{
  "user_message": {
    "id": "cmsg_001",
    "role": "user",
    "content": "Focus more on routing mechanisms",
    "timestamp": "..."
  },
  "orchestrator_response": {
    "id": "cmsg_002",
    "role": "orchestrator",
    "content": "Understood. I'll adjust the research plan to prioritize routing...",
    "metadata": {
      "actions": ["updated_plan", "spawned_agent"],
      "agent_run_ids": ["arun_3"]
    },
    "timestamp": "..."
  }
}
```

#### GET /orchestrator/sessions/{session_id}/chat
Get conversation history.

**Query params**: `limit` (default 50), `offset` (default 0)

**Response** (200):
```json
{
  "messages": [
    { "id": "cmsg_001", "role": "user", "content": "...", "timestamp": "..." },
    { "id": "cmsg_002", "role": "orchestrator", "content": "...", "metadata": {...}, "timestamp": "..." }
  ],
  "total": 24
}
```

### Fleet Control

#### POST /orchestrator/sessions/{session_id}/pause-all
Pause all running agents in this session.

**Response** (200):
```json
{
  "paused_count": 3,
  "agent_run_ids": ["arun_1", "arun_2", "arun_3"]
}
```

#### POST /orchestrator/sessions/{session_id}/resume-all
Resume all paused agents (creates new runs continuing their work).

**Response** (200):
```json
{
  "resumed_count": 3,
  "new_agent_run_ids": ["arun_4", "arun_5", "arun_6"]
}
```

#### POST /orchestrator/sessions/{session_id}/stop-all
Stop all agents permanently.

**Response** (200):
```json
{
  "stopped_count": 3,
  "total_tokens_consumed": 85000,
  "total_steps_taken": 15
}
```

#### POST /orchestrator/sessions/{session_id}/synthesize
Request a synthesis of all agent findings.

**Response** (200):
```json
{
  "synthesis_item_id": "ri_abc123",
  "summary": "Cross-cutting analysis of 3 agent runs..."
}
```

---

## MCP Tools

### orchestrator_chat
Send a message to the orchestrator and get a response.

**Parameters**: `session_id` (string, optional — creates new session if omitted), `message` (string)

**Returns**: Orchestrator response text + any actions taken.

### orchestrator_status
Get current orchestrator session status including agents.

**Parameters**: `session_id` (string, optional — uses active session if omitted)

**Returns**: Session status, agent summaries, budget usage.

### orchestrator_pause_all
Pause all running agents in the active session.

**Parameters**: `session_id` (string, optional)

**Returns**: Count of paused agents.

### orchestrator_resume_all
Resume all paused agents.

**Parameters**: `session_id` (string, optional)

**Returns**: Count of resumed agents, new run IDs.

### orchestrator_stop_all
Stop all agents permanently.

**Parameters**: `session_id` (string, optional)

**Returns**: Count of stopped agents, total resources consumed.

---

## CLI Commands

All under `python -m src.cli.orchestrator`:

### chat send
```bash
orchestrator chat send --session-id <id> "Your message here"
# If --session-id omitted, uses the most recent active session (or creates new)
```

### chat history
```bash
orchestrator chat history --session-id <id> --limit 20
```

### status
```bash
orchestrator status [session_id]
# Shows session info, agent statuses, budget usage
```

### pause-all
```bash
orchestrator pause-all [session_id]
```

### resume-all
```bash
orchestrator resume-all [session_id]
```

### stop-all
```bash
orchestrator stop-all [session_id]
```

### sessions list
```bash
orchestrator sessions list --status active
```

---

## UI Routes

### GET /ui/orchestrator
Main orchestrator page — chat interface with side panel for agent status.

### GET /ui/orchestrator/sessions/{session_id}
View a specific session's chat + agents.

### POST /ui/orchestrator/chat
Send a chat message (form POST, HTMX).

### GET /ui/partials/orchestrator-chat/{session_id}
HTMX partial: chat messages for polling.

### GET /ui/partials/orchestrator-agents/{session_id}
HTMX partial: agent status cards for polling.
