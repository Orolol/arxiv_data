# Feature Specification: Research Orchestrator

**Feature Branch**: `005-research-orchestrator`
**Created**: 2026-02-01
**Status**: Draft
**Input**: User description: "A master agent that launches multiple research agents on different subjects, has the full research room context, supports user chat interaction, sets global research goals, and provides fleet control (pause/resume/stop all agents)."

## User Scenarios & Testing *(mandatory)*

### User Story 1 — User Chats with Orchestrator to Define Research Goals (Priority: P1)

A researcher opens a chat interface and describes a high-level research goal in natural language (e.g., "I want to understand the current state of Mixture-of-Experts architectures — routing mechanisms, scaling laws, and deployment challenges"). The orchestrator acknowledges the goal, asks clarifying questions if needed, and decomposes it into concrete sub-topics. The user can refine, add constraints, or redirect the orchestrator's focus through follow-up messages. The orchestrator maintains conversation history so the user can return later and continue where they left off.

**Why this priority**: Without the chat interface, the orchestrator has no way to receive instructions or communicate with the user. This is the foundational interaction model.

**Independent Test**: Open the chat interface, send a research goal message, receive a structured response showing the orchestrator's understanding and proposed decomposition. Send a follow-up to refine. Verify conversation history persists across page reloads.

**Acceptance Scenarios**:

1. **Given** the orchestrator chat is open, **When** the user sends a research goal message, **Then** the orchestrator responds with its understanding of the goal and a proposed breakdown into sub-topics within 10 seconds.
2. **Given** an active conversation with a stated goal, **When** the user sends a follow-up message refining the goal (e.g., "focus more on routing, skip deployment"), **Then** the orchestrator updates its plan accordingly and confirms the change.
3. **Given** a previous conversation exists, **When** the user returns to the chat, **Then** the full conversation history is visible and the orchestrator remembers the current research context.

---

### User Story 2 — Orchestrator Launches and Manages Research Agents (Priority: P1)

After the user confirms a research plan, the orchestrator autonomously spawns research agents — one per sub-topic — with appropriate directives, step budgets, and token budgets. The orchestrator monitors running agents, tracks their progress, and reports status updates in the chat. The user can see all active agents, their current status, and what they've produced so far.

**Why this priority**: This is the core value proposition — the orchestrator translating a high-level goal into parallel agent work.

**Independent Test**: Set a research goal via chat, confirm the plan, verify that multiple agent runs are created with distinct directives. Check that the orchestrator reports their creation and ongoing status.

**Acceptance Scenarios**:

1. **Given** a confirmed research plan with 3 sub-topics, **When** the orchestrator executes the plan, **Then** 3 separate agent runs are created, each with a directive matching one sub-topic.
2. **Given** agents are running, **When** the user asks "what's the status?", **Then** the orchestrator responds with a summary of each agent's progress (steps completed, items created, current phase).
3. **Given** an agent completes its run, **When** the orchestrator detects this, **Then** it reports the completion in the chat and summarizes key findings from that agent.

---

### User Story 3 — Fleet Control: Pause, Resume, and Stop All Agents (Priority: P2)

The user can issue fleet-wide commands through the chat or dedicated UI controls: "pause all agents", "resume all agents", "stop everything". The orchestrator executes these commands across all agents it has spawned. Paused agents remember their position so they can be resumed from where they left off. The user can also stop or pause individual agents by name or topic.

**Why this priority**: Essential for cost control and operator safety, but the system can function without it in early testing.

**Independent Test**: Launch 3 agents, issue "pause all", verify all agents stop. Issue "resume all", verify they restart. Issue "stop agent on topic X", verify only that agent stops.

**Acceptance Scenarios**:

1. **Given** 3 agents are running, **When** the user says "pause all", **Then** all 3 agents stop within 15 seconds and their status shows "paused".
2. **Given** 3 agents are paused, **When** the user says "resume all", **Then** all 3 agents resume from where they left off with their remaining budgets.
3. **Given** 3 agents are running, **When** the user says "stop the routing agent", **Then** only the agent working on routing stops; the other 2 continue.
4. **Given** agents are running, **When** the user says "stop everything", **Then** all agents stop permanently and the orchestrator confirms total resources consumed.

---

### User Story 4 — Orchestrator Synthesizes Cross-Agent Findings (Priority: P2)

The orchestrator periodically reads the full research room — all threads, all agents' outputs — and produces synthesis items: cross-cutting insights, identified contradictions between agents' findings, and gap analyses. These meta-insights are posted to the research room and reported in the chat. The user can ask the orchestrator to synthesize on demand ("what have we learned so far?").

**Why this priority**: This is the unique value of having an orchestrator vs. just running agents independently. However, agents can operate without it.

**Independent Test**: Run 2 agents on related topics until they each produce 3+ items. Ask the orchestrator "synthesize findings". Verify it produces a cross-cutting insight that references items from both agents.

**Acceptance Scenarios**:

1. **Given** multiple agents have produced research items, **When** the user asks "what have we learned so far?", **Then** the orchestrator produces a synthesis that references findings from multiple agents and identifies themes.
2. **Given** two agents have produced contradictory findings on the same topic, **When** the orchestrator synthesizes, **Then** it explicitly identifies the contradiction and proposes a resolution path.
3. **Given** agents have collectively explored a topic, **When** the orchestrator synthesizes, **Then** it identifies remaining gaps — sub-topics not yet covered — and suggests whether to spawn new agents.

---

### User Story 5 — Global Budget Management (Priority: P3)

The user sets a global budget for the entire research session (total tokens, total steps across all agents). The orchestrator allocates portions of this budget to each sub-agent and tracks total consumption. When the global budget approaches its limit, the orchestrator proactively winds down agents, prioritizing those that have made the least progress. The user can see a real-time budget dashboard.

**Why this priority**: Important for production use and cost management, but not needed for core functionality validation.

**Independent Test**: Set a global token budget of 100,000, launch 3 agents. Verify the orchestrator allocates budgets summing to ≤100,000. Verify that when 80% is consumed, the orchestrator begins winding down lower-priority agents.

**Acceptance Scenarios**:

1. **Given** a global budget of 100,000 tokens, **When** the orchestrator spawns 3 agents, **Then** the sum of their individual token budgets does not exceed 100,000.
2. **Given** a global budget is 80% consumed, **When** the orchestrator evaluates, **Then** it stops the least productive agent and reallocates remaining budget to the most productive one.
3. **Given** agents are running, **When** the user asks "how much budget is left?", **Then** the orchestrator reports total consumed, total remaining, and per-agent breakdown.

---

### Edge Cases

- What happens when the user sets a research goal but the knowledge base is empty? The orchestrator should report this and suggest ingesting papers first.
- What happens when the user tries to launch more agents than the system can handle concurrently? The orchestrator should queue excess agents and run them as slots free up (maximum 5 concurrent agents).
- What happens when the user sends a chat message while no orchestrator session exists? A new session should be created automatically.
- What happens when an agent fails repeatedly? The orchestrator should report the failure, not retry indefinitely, and suggest the user adjust the directive or model.
- What happens when the user sends contradictory instructions (e.g., "focus on routing" then "ignore routing")? The orchestrator should confirm the latest instruction takes precedence and update the plan.
- What happens when all agents complete but the user hasn't reviewed results? The orchestrator should post a final summary and wait for further instructions.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST provide a persistent chat interface where the user converses with the orchestrator in natural language.
- **FR-002**: System MUST store all conversation messages permanently and maintain history across sessions. When invoking the LLM, the system MUST use a windowed context strategy: send only the most recent messages plus a rolling summary of older conversation.
- **FR-003**: Orchestrator MUST decompose a high-level research goal into distinct sub-topics suitable for individual agent runs.
- **FR-004**: Orchestrator MUST autonomously create and launch research agent runs for each sub-topic, with appropriate directives and budgets.
- **FR-005**: Orchestrator MUST monitor all spawned agents and report status changes (started, completed, failed, stopped) in the chat.
- **FR-006**: System MUST support fleet commands: pause all, resume all, stop all, and selective pause/stop of individual agents by topic or identifier.
- **FR-007**: Orchestrator MUST read the full research room context (all agents' outputs, all threads) to maintain global awareness.
- **FR-008**: Orchestrator MUST produce synthesis research items that cross-reference findings from multiple agents.
- **FR-009**: System MUST track global resource consumption (tokens, steps) across all agents spawned by the orchestrator.
- **FR-010**: System MUST support a global budget that caps total resource consumption across all sub-agents.
- **FR-011**: Orchestrator MUST be a singleton — only one orchestrator session can be active at a time.
- **FR-012**: System MUST provide the chat interface via the web UI (full interactive chat), API (send message / get history endpoints), MCP (send/history tools), and CLI (single-message commands: `chat send`, `chat history`).
- **FR-013**: Orchestrator MUST be able to dynamically spawn additional agents or stop existing ones based on emerging findings or user requests.

### Key Entities

- **OrchestratorSession**: Represents a conversation session between the user and the orchestrator. Contains the research goal, conversation history, list of spawned agent run IDs, global budget, and status (active/paused/completed).
- **ChatMessage**: A single message in the orchestrator conversation. Has a role (user or orchestrator), content, timestamp, and optional metadata (e.g., agent actions taken, items referenced).
- **ResearchPlan**: The orchestrator's decomposition of the user's goal into sub-topics. Contains sub-topic descriptions, assigned agent run IDs, allocated budgets, and priority ordering.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: User can go from stating a research goal to having 3+ agents running on sub-topics in under 2 minutes of interaction.
- **SC-002**: Orchestrator responds to user chat messages within 10 seconds.
- **SC-003**: "Pause all" and "stop all" commands take effect on all running agents within 15 seconds.
- **SC-004**: Orchestrator synthesis items reference findings from at least 2 different agents when multiple agents have produced output.
- **SC-005**: Global budget tracking is accurate to within 5% of actual token consumption.
- **SC-006**: Conversation history persists and is fully retrievable after the user closes and reopens the interface.
- **SC-007**: The orchestrator manages up to 5 concurrent research agents without loss of monitoring or control capability.

## Assumptions

- The existing research agent infrastructure (agent loop, agent service, research room) from feature 004 is fully operational and stable.
- The orchestrator uses the same LLM infrastructure as individual research agents (via the existing LLM provider).
- "Pause" is implemented as a graceful stop with intent to resume; the agent's progress (items created, observations made) is preserved, and a new run can continue the work from where the previous left off.
- The orchestrator follows an event-driven execution model: it activates on user messages, agent status changes (completion/failure), or a periodic timer (e.g., every 60 seconds). It does not run as a persistent background loop consuming resources.
- The orchestrator is single-tenant — one user interacts with it at a time. Multi-user orchestration is out of scope.
- The chat interface follows the same UI patterns as the existing web application (same styling, navigation, template system).

## Clarifications

### Session 2026-02-01

- Q: How should the orchestrator run between user messages? → A: Event-driven — wakes on triggers: user message, agent status change, or periodic timer (e.g., every 60s). Not a persistent background loop.
- Q: How much conversation history should the orchestrator retain and use as LLM context? → A: All messages stored permanently, but LLM receives only last N messages plus a rolling summary of older context.
- Q: What chat experience should the CLI provide? → A: Single-message commands (e.g., `chat send "message"`, `chat history`). No interactive REPL. Full chat experience is via the web UI.

## Out of Scope

- Multi-user / multi-tenant orchestration (multiple humans each with their own orchestrator).
- Agent-to-agent direct communication (agents communicate only through the research room; the orchestrator reads the room but does not relay messages between agents).
- Autonomous orchestrator operation without user initiation (the orchestrator always starts from a user-provided goal).
- Integration with external data sources beyond the existing knowledge base.
