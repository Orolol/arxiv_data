# Data Model: Research Orchestrator

## New Entities

### OrchestratorSession

Represents a single orchestrator conversation and research campaign.

| Field | Type | Description |
|-------|------|-------------|
| id | string | Primary key, format: `osess_{hex12}` |
| status | enum | `active`, `paused`, `completed` |
| research_goal | text | The user's high-level research goal (from first message or updated) |
| research_plan | JSON | Serialized `ResearchPlan` — sub-topics, budgets, agent assignments |
| context_summary | text | Rolling LLM-generated summary of older conversation (for context window) |
| agent_run_ids | JSON array | List of agent run IDs spawned by this session |
| global_token_budget | integer | Total token budget across all agents (0 = unlimited) |
| global_step_budget | integer | Total step budget across all agents (0 = unlimited) |
| total_tokens_used | integer | Sum of tokens consumed by all spawned agents |
| total_steps_used | integer | Sum of steps taken by all spawned agents |
| created_at | datetime | Session creation timestamp |
| updated_at | datetime | Last activity timestamp |

**Indexes**: `idx_orchestrator_session_status` on (status)

**State transitions**:
- `active` → `paused` (user pauses)
- `active` → `completed` (user ends session or goal achieved)
- `paused` → `active` (user resumes)
- `paused` → `completed` (user ends while paused)

### ChatMessage

A single message in the orchestrator conversation.

| Field | Type | Description |
|-------|------|-------------|
| id | string | Primary key, format: `cmsg_{hex12}` |
| session_id | string | FK → OrchestratorSession.id |
| role | enum | `user`, `orchestrator`, `system` |
| content | text | Message content (plain text or markdown) |
| metadata | JSON | Optional: actions taken, agent_run_ids referenced, items_created |
| timestamp | datetime | When the message was sent |

**Indexes**: `idx_chat_message_session` on (session_id, timestamp)

### ResearchPlan (embedded JSON, not a table)

Stored as JSON in `OrchestratorSession.research_plan`.

```
{
  "sub_topics": [
    {
      "id": "st_001",
      "description": "MoE routing mechanisms — Top-K, expert choice, hash-based",
      "priority": 1,
      "agent_run_id": "arun_abc123" | null,
      "allocated_token_budget": 30000,
      "allocated_step_budget": 10,
      "status": "pending" | "active" | "completed" | "cancelled"
    }
  ],
  "version": 1,
  "last_updated": "2026-02-01T12:00:00"
}
```

## Modified Entities

### AgentRun (existing, from 004)

**New field**:

| Field | Type | Description |
|-------|------|-------------|
| orchestrator_session_id | string (nullable) | FK → OrchestratorSession.id. Null if run was created independently (not by orchestrator). |

**New index**: `idx_agent_run_orchestrator` on (orchestrator_session_id)

This allows the orchestrator to query all runs it spawned and enables the UI to show which session an agent belongs to.

## Relationships

```
OrchestratorSession 1──────* ChatMessage       (session_id)
OrchestratorSession 1──────* AgentRun          (orchestrator_session_id)
OrchestratorSession        contains ResearchPlan (embedded JSON)
AgentRun           1──────* AgentRunLog        (existing from 004)
AgentRun           *──────* ResearchItem       (via items_created JSON array)
```
