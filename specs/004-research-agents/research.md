# Research: Autonomous Research Agents

**Date**: 2026-02-01
**Feature**: 004-research-agents

## R1: Agent Loop Architecture

**Decision**: Observe-Think-Act-Evaluate loop with structured LLM outputs via instructor/litellm.

**Rationale**: The codebase already has `LLMProvider` with `generate_structured()` using instructor+litellm. Each loop step produces a typed Pydantic model (e.g., `ObservationPlan`, `ResearchIdea`, `NextAction`), making the agent deterministic and testable. The loop calls existing services (ResearchService, ExperimentService, KGService) directly — not via MCP or HTTP.

**Alternatives considered**:
- MCP-based agent (LLM calls tools via MCP): Higher latency, harder to test, requires MCP client setup. Better for external agents but overkill for internal orchestration.
- Free-form generation + parsing: Less reliable, harder to validate outputs.

## R2: Agent Run Persistence

**Decision**: New `agent_runs` SQLite table to persist run state. AgentRun tracks directive, budgets, progress, and status.

**Rationale**: Enables monitoring via existing UI/API, survives restarts, provides audit trail. Follows existing pattern of SQLite-first storage.

**Alternatives considered**:
- In-memory only: Simpler but no observability or restart tolerance.
- Separate database: Unnecessary complexity when SQLite handles the load.

## R3: Concurrency Model

**Decision**: Python `asyncio.create_task()` for concurrent agents within the FastAPI process. Each agent run is an independent async task.

**Rationale**: FastAPI already runs on asyncio. No need for Celery/Redis for the expected scale (2-5 concurrent agents). Agent loop steps are I/O-bound (LLM calls, DB queries), so async is natural.

**Alternatives considered**:
- Celery/Redis: Heavy infrastructure for low concurrency needs.
- Multiprocessing: SQLite WAL handles concurrent reads but write contention increases with separate processes.
- Threading: GIL limits CPU-bound work, but agents are I/O-bound so threads would work. Async is simpler with FastAPI.

## R4: Budget Enforcement

**Decision**: Step counter incremented per loop iteration. Token counter tracked via litellm callback. Both checked at loop top — agent stops gracefully when either is exhausted.

**Rationale**: litellm already tracks token usage in response metadata. Step budget is a simple counter. Both are stored in AgentRun for monitoring.

**Alternatives considered**:
- Time-based budget: Less predictable, harder to reason about costs.
- Cost-based budget: Requires price lookups per model, fragile.

## R5: Agent Decision Models (Structured Outputs)

**Decision**: Define Pydantic models for each agent decision point:

1. `ObservationPlan` — what to look at next (KB search queries, thread reads, KG exploration)
2. `ResearchInsight` — an idea/critique/finding to post, with referenced papers and reasoning
3. `ExperimentDesign` — hypothesis, methodology, config for a proposed experiment
4. `ExperimentExecution` — how to run the experiment (what data to gather, what to compute)
5. `ProgressEvaluation` — assess progress vs directive, decide whether to continue/pivot/stop
6. `RunSummary` — final summary of the run

**Rationale**: Each model constrains LLM output to valid actions. Models can enforce that referenced_papers is non-empty, that item_type is a valid enum, etc. Testable without LLM by constructing models directly.

## R6: Similarity/Dedup Strategy

**Decision**: Before posting any research item, the agent calls `ResearchService.create_item()` which already returns `similar_items` (top-5 via LanceDB). The agent's `ResearchInsight` model includes a `related_items` field. If similarity > threshold (configurable, default 0.85), the agent references the existing item instead of posting a duplicate.

**Rationale**: Leverages existing infrastructure. No new similarity logic needed.

## R7: CLI vs API for Agent Management

**Decision**: Both. API endpoints for programmatic control (start/stop/status), CLI commands via Typer for operator convenience. Follows existing pattern where API is primary and CLI wraps it.

**Rationale**: API needed for UI integration. CLI needed for operator workflow. Typer already in dependencies.
