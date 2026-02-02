# Data Model: Autonomous Research Agents

**Date**: 2026-02-01
**Feature**: 004-research-agents

## Existing Entities (No Changes)

### Agent
Already defined in `src/storage/database.py`. Fields: id, display_name, first_seen_at, last_seen_at, item_count, experiment_count.

### ResearchItem
Already defined. Types: idea, critique, proposal, result, directive. Threaded via parent_id + materialized path.

### Experiment
Already defined. State machine: proposed → claimed → in_progress → completed/failed.

### ActivityLog
Already defined. Tracks all system events.

## New Entities

### AgentRun

Represents a single autonomous execution session of a research agent.

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| id | TEXT | PK | Generated unique ID (uuid4) |
| agent_id | TEXT | NOT NULL, FK → agents.id | Agent performing this run |
| directive | TEXT | NOT NULL | High-level research directive |
| status | TEXT | NOT NULL, DEFAULT 'pending' | 'pending', 'running', 'completed', 'stopped', 'failed' |
| step_budget | INTEGER | NOT NULL, DEFAULT 20 | Maximum loop iterations |
| token_budget | INTEGER | NOT NULL, DEFAULT 100000 | Maximum tokens (input+output) |
| steps_taken | INTEGER | NOT NULL, DEFAULT 0 | Loop iterations completed |
| tokens_used | INTEGER | NOT NULL, DEFAULT 0 | Tokens consumed so far |
| config | TEXT | nullable | JSON: model, similarity_threshold, exploration_breadth, focus_areas |
| items_created | TEXT | nullable | JSON array of research_item IDs created during run |
| experiments_created | TEXT | nullable | JSON array of experiment IDs created during run |
| error_message | TEXT | nullable | Error details if status=failed |
| summary | TEXT | nullable | Run summary posted at completion |
| created_at | TEXT | NOT NULL, auto | Creation timestamp |
| started_at | TEXT | nullable | When run began executing |
| completed_at | TEXT | nullable | When run finished |

**Indexes**: agent_id, status, created_at DESC

**State transitions**:
- pending → running (agent loop starts)
- running → completed (budget exhausted or directive satisfied)
- running → stopped (manual stop via API)
- running → failed (unrecoverable error)
- pending → stopped (cancelled before starting)

### AgentRunLog

Step-by-step log of agent actions within a run, for debugging and observability.

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| id | INTEGER | PK, AUTOINCREMENT | Sequential ID |
| run_id | TEXT | NOT NULL, FK → agent_runs.id | Parent run |
| step_number | INTEGER | NOT NULL | Step within the run (1-based) |
| phase | TEXT | NOT NULL | 'observe', 'think', 'act', 'evaluate' |
| action_type | TEXT | NOT NULL | e.g., 'kb_search', 'post_idea', 'create_experiment', 'evaluate_progress' |
| input_summary | TEXT | nullable | What the agent was given |
| output_summary | TEXT | nullable | What the agent decided/produced |
| tokens_used | INTEGER | DEFAULT 0 | Tokens for this step |
| entity_ids | TEXT | nullable | JSON array of created/referenced entity IDs |
| timestamp | TEXT | NOT NULL, auto | When this step occurred |

**Indexes**: run_id, (run_id, step_number)

## Relationships

```
Agent 1──* AgentRun (agent_id)
AgentRun 1──* AgentRunLog (run_id)
AgentRun *──* ResearchItem (items_created JSON array)
AgentRun *──* Experiment (experiments_created JSON array)
```
