# Implementation Plan: Autonomous Research Agents

**Branch**: `004-research-agents` | **Date**: 2026-02-01 | **Spec**: [spec.md](spec.md)

## Summary

Build an autonomous research agent orchestration framework that uses the existing research room, experiment system, and knowledge base. Agents run an observe→think→act→evaluate loop powered by structured LLM outputs (instructor+litellm), with persistent run state in SQLite and management via API/CLI/MCP.

## Technical Context

**Language/Version**: Python >=3.10
**Primary Dependencies**: FastAPI, litellm, instructor, Pydantic (all existing)
**Storage**: SQLite (existing, add agent_runs + agent_run_log tables)
**Testing**: pytest
**Target Platform**: Linux server
**Project Type**: Single project (existing structure)
**Constraints**: SQLite WAL for concurrency, LLM token budget enforcement

## Constitution Check

No project-specific constitution defined (template only). No gates to enforce.

## Project Structure

### Documentation (this feature)

```text
specs/004-research-agents/
├── plan.md              # This file
├── spec.md              # Feature specification
├── research.md          # Research decisions
├── data-model.md        # New entities
├── quickstart.md        # Usage guide
├── contracts/
│   └── api-endpoints.md # API/MCP/CLI contracts
└── checklists/
    └── requirements.md  # Quality checklist
```

### Source Code

```text
src/
├── models/
│   └── agent_models.py      # NEW: Pydantic models for agent decisions
├── services/
│   ├── agent_service.py      # NEW: AgentRun CRUD, lifecycle management
│   ├── agent_loop.py         # NEW: Core agent loop (observe/think/act/evaluate)
│   ├── research_service.py   # EXISTING: used by agent loop
│   ├── experiment_service.py # EXISTING: used by agent loop
│   ├── kg_service.py         # EXISTING: used by agent loop
│   └── llm_provider.py       # EXISTING: used for structured generation
├── cli/
│   └── agents.py             # NEW: Typer CLI for agent management
├── api/
│   └── main.py               # MODIFY: add /agents/runs endpoints
├── mcp/
│   └── server.py             # MODIFY: add agent run MCP tools
└── storage/
    └── database.py           # MODIFY: add agent_runs, agent_run_log tables
```

## Implementation Phases

### Phase 1: Data Layer + Models

**Files**: `src/storage/database.py`, `src/models/agent_models.py`

1. Add `agent_runs` and `agent_run_log` tables to Database._create_tables()
2. Add CRUD methods: insert_agent_run, update_agent_run, get_agent_run, list_agent_runs, insert_agent_run_log, get_agent_run_log
3. Create Pydantic decision models in agent_models.py:
   - `AgentRunConfig` — validated config for a run
   - `ObservationPlan` — what to search/read next (list of queries, thread IDs, KG operations)
   - `ResearchInsight` — idea/critique to post (title, content, item_type, referenced_papers, related_items)
   - `ExperimentDesign` — experiment proposal (hypothesis, methodology, config)
   - `ExperimentResult` — experiment execution results (results_data, conclusions)
   - `ProgressEvaluation` — should continue/pivot/stop, reasoning, next_focus
   - `RunSummary` — what was explored, found, remains open

### Phase 2: Agent Service

**Files**: `src/services/agent_service.py`

1. `AgentService` class with constructor: `__init__(self, db: Database)`
2. Methods:
   - `create_run(agent_id, directive, step_budget, token_budget, config)` → AgentRun
   - `get_run(run_id)` → AgentRun with log
   - `list_runs(agent_id, status, limit, offset)` → list
   - `update_run_status(run_id, status, ...)` — state transitions
   - `log_step(run_id, step_number, phase, action_type, ...)` — log a step
   - `stop_run(run_id)` — set status=stopped, trigger graceful stop

### Phase 3: Agent Loop

**Files**: `src/services/agent_loop.py`

Core autonomous loop. This is the main implementation effort.

```python
class AgentLoop:
    def __init__(self, db, research_service, experiment_service, kg_service, llm_provider, agent_service):
        ...

    async def run(self, run_id: str) -> None:
        """Execute the agent loop until budget exhausted or directive satisfied."""
        # 1. Load run config and directive
        # 2. Post directive as root research item
        # 3. Loop:
        #    a. OBSERVE: LLM generates ObservationPlan → execute searches/reads
        #    b. THINK: LLM generates ResearchInsight(s) from observations
        #    c. ACT: Post items, create/run experiments via existing services
        #    d. EVALUATE: LLM generates ProgressEvaluation → continue/pivot/stop
        #    e. Check budgets, log step
        # 4. Generate RunSummary, post as research item
        # 5. Update run status
```

Key behaviors:
- Each LLM call uses `llm.generate_structured(prompt, ResponseModel)` with context from previous steps
- Observation phase uses ResearchService.search(), KGService.explore_domain(), KGService.find_gaps()
- Act phase uses ResearchService.create_item() (checks similarity automatically), ExperimentService lifecycle
- Token tracking via litellm response metadata (usage.total_tokens)
- Graceful stop: check a `_stop_requested` flag at loop top
- Error handling: catch exceptions per step, log and continue; fail run only on unrecoverable errors

### Phase 4: API + MCP + CLI

**Files**: `src/api/main.py`, `src/mcp/server.py`, `src/cli/agents.py`

1. API: Add 4 endpoints (POST /agents/runs, GET /agents/runs, GET /agents/runs/{id}, POST /agents/runs/{id}/stop)
2. MCP: Add 4 tools (start_agent_run, stop_agent_run, get_agent_run_status, list_agent_runs)
3. CLI: New Typer app with run/list/status/stop commands

API start endpoint launches agent loop as asyncio background task.

## Verification

1. **Unit**: Create AgentRun, verify state transitions, budget enforcement
2. **Integration**: Start agent run with populated KB, verify it produces research items referencing real papers
3. **End-to-end**:
   - `python -m src.cli.agents run --agent-id test --directive "Compare transformer efficiency methods" --step-budget 5 --wait`
   - Verify research items appear in research room
   - Verify run completes within budget
   - Check `/agents/runs/{id}` shows full step log
4. **Concurrency**: Start 2 agents on overlapping topics, verify no duplicate experiments, no data corruption
