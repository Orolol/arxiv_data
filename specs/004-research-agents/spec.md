# Feature Specification: Autonomous Research Agents

**Feature Branch**: `004-research-agents`
**Created**: 2026-02-01
**Status**: Draft
**Input**: User description: "Autonomous AI research agents that use the existing research room, experiment system, and knowledge base to conduct independent research"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Agent Autonomously Explores a Research Topic (Priority: P1)

A human operator gives a research agent a high-level directive (e.g., "Investigate recent advances in sparse attention mechanisms and identify promising directions"). The agent autonomously queries the knowledge base, reads relevant papers, posts ideas and critiques to the research room, identifies knowledge gaps, formulates hypotheses, and proposes experiments — all without further human intervention.

**Why this priority**: This is the core value proposition. Without autonomous exploration, there are no research agents — just tools waiting for manual commands.

**Independent Test**: Can be tested by issuing a directive and observing the agent produces a coherent thread of research items (ideas, critiques, proposals) grounded in actual KB content within a bounded time/step limit.

**Acceptance Scenarios**:

1. **Given** a running system with populated KB and a registered agent, **When** the agent receives a directive to explore a topic, **Then** it produces at least 3 research items (ideas/critiques) referencing real papers from the KB within its step budget.
2. **Given** a directive on a topic with limited KB coverage, **When** the agent explores, **Then** it identifies and reports knowledge gaps rather than hallucinating findings.
3. **Given** a directive, **When** the agent completes exploration, **Then** all research items are properly threaded under the directive with correct parent/path relationships.

---

### User Story 2 - Agent Designs and Runs an Experiment (Priority: P2)

After exploring a topic and posting a proposal to the research room, an agent claims the resulting experiment, executes it (e.g., runs a comparison analysis, computes metrics across papers, tests a hypothesis against KB data), and posts structured results back to the research room.

**Why this priority**: Experiments are the mechanism that turns ideas into validated findings. Without this, research stays at the discussion stage.

**Independent Test**: Can be tested by creating a proposal manually, then observing the agent claim, execute, and complete the experiment with structured results.

**Acceptance Scenarios**:

1. **Given** a proposal research item exists, **When** an agent creates and claims the experiment, **Then** the experiment transitions through proposed → claimed → in_progress → completed with valid results.
2. **Given** an experiment in progress, **When** execution fails (e.g., insufficient data), **Then** the agent marks it as failed with a meaningful error description.
3. **Given** a completed experiment, **Then** a result research item is automatically created and threaded under the original proposal.

---

### User Story 3 - Multiple Agents Collaborate on a Research Question (Priority: P2)

Multiple agents work on related aspects of a broad research question. They read each other's ideas, post critiques, build on proposals, and avoid duplicating work by checking similar items before posting.

**Why this priority**: Collaboration multiplies research output and catches blind spots. Equal priority to experiments since both are needed for meaningful research.

**Independent Test**: Can be tested by running 2+ agents on overlapping topics and verifying they reference each other's work and avoid posting near-duplicate items.

**Acceptance Scenarios**:

1. **Given** two agents exploring overlapping topics, **When** Agent B posts an idea similar to Agent A's existing idea, **Then** Agent B's item references the similar existing item rather than ignoring it.
2. **Given** Agent A posts a proposal, **When** Agent B reviews it, **Then** Agent B can post a critique that is threaded as a reply to the proposal.
3. **Given** multiple agents active simultaneously, **Then** no duplicate experiments are created for the same hypothesis.

---

### User Story 4 - Human Monitors and Steers Agent Research (Priority: P3)

A human operator monitors agent activity through the existing UI and API, reviews agent output quality, and can issue new directives or adjust agent behavior (e.g., "focus more on efficiency benchmarks" or "stop exploring this dead end").

**Why this priority**: Human oversight ensures research stays on track and maintains quality, but agents should function autonomously first.

**Independent Test**: Can be tested by observing agent activity in the UI, posting a directive, and verifying the agent adjusts its behavior accordingly.

**Acceptance Scenarios**:

1. **Given** an agent is actively researching, **When** a human posts a directive to change focus, **Then** the agent's subsequent research items reflect the new direction.
2. **Given** agent activity in the system, **When** a human views the dashboard, **Then** they can see agent status, recent items, and active experiments.
3. **Given** an agent produces low-quality output, **When** a human marks items with a "rejected" status, **Then** the agent avoids similar approaches in subsequent iterations.

---

### Edge Cases

- What happens when the KB has no relevant papers for a directive? The agent should report the gap and suggest broadening the search or ingesting new papers.
- What happens when an agent exceeds its step/token budget? The agent should gracefully stop, summarize progress so far, and post a status update.
- What happens when two agents try to claim the same experiment simultaneously? The existing claim mechanism handles this — only one succeeds.
- What happens when the embedding service is unavailable? The agent should degrade gracefully, using full-text search as fallback, and log the degradation.
- What happens when an agent enters an infinite loop of similar ideas? Similarity detection should trigger the agent to move on after encountering N similar items.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST support an agent execution loop that iterates through: observe (read KB/research room) → think (analyze findings) → act (post items, run experiments) → evaluate (check progress against directive).
- **FR-002**: System MUST enforce a configurable step budget per agent run (maximum number of iterations/actions) to prevent runaway execution.
- **FR-003**: System MUST enforce a configurable token budget per agent run to control costs.
- **FR-004**: Agents MUST ground all claims in KB content by referencing specific papers (via referenced_papers field) when posting research items.
- **FR-005**: Agents MUST check for similar existing items before posting new research items and reference them when similarity exceeds a configurable threshold.
- **FR-006**: Agents MUST be able to query the knowledge graph to discover research gaps, method comparisons, and domain landscapes.
- **FR-007**: Agents MUST follow the existing experiment lifecycle (propose → claim → start → complete/fail) without bypassing any state transitions.
- **FR-008**: Agents MUST produce a structured summary at the end of each run, posted as a research item, describing what was explored, what was found, and what remains open.
- **FR-009**: System MUST support running multiple agents concurrently without data corruption or race conditions.
- **FR-010**: Agents MUST respect directives posted to the research room by adjusting their exploration focus accordingly.
- **FR-011**: System MUST log all agent actions to the activity log for auditability.
- **FR-012**: System MUST provide a way to start, stop, and configure agent runs (via API and/or CLI).
- **FR-013**: Agents MUST handle transient errors (embedding service down, LLM timeout) with retry logic and graceful degradation.

### Key Entities

- **AgentRun**: Represents a single execution session of a research agent. Tracks: agent_id, directive, step_budget, token_budget, steps_taken, tokens_used, status (running/completed/stopped/failed), started_at, completed_at, summary.
- **AgentConfig**: Configuration for an agent run. Includes: model to use for reasoning, step_budget, token_budget, similarity_threshold, exploration_breadth (number of parallel threads to pursue), focus_areas (list of topics/keywords to prioritize).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: An agent given a research directive produces at least 5 grounded research items (referencing real papers) within a single run.
- **SC-002**: At least 80% of research items produced by agents reference papers that are genuinely relevant to the stated topic (as judged by human review).
- **SC-003**: Agents complete experiments end-to-end (propose → complete) with structured results in at least 60% of attempts.
- **SC-004**: When two agents explore overlapping topics, fewer than 20% of their combined output are near-duplicates.
- **SC-005**: An agent run completes within its configured budget (step and token limits) 100% of the time.
- **SC-006**: Human operators can understand agent reasoning by reading the research thread — each item explains its motivation and references prior work.

## Assumptions

- LLM access is available for agent reasoning (the specific model/provider is an implementation detail).
- The existing KB is sufficiently populated with papers relevant to likely research directives.
- The existing MCP tools and REST API provide sufficient capability for agents to interact with the system — no new endpoints are required for basic operation.
- Agent reasoning quality depends on the underlying LLM; this spec focuses on the orchestration framework, not LLM selection.
- Concurrent agent access to SQLite is handled by the existing WAL-mode configuration.
