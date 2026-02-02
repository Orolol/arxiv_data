# Feature Specification: React Research UI

**Feature Branch**: `006-react-research-ui`
**Created**: 2026-02-02
**Status**: Draft
**Input**: Redesign the application UI to provide a research-focused chat experience backed by an arXiv knowledge base, with knowledge base management and system configuration.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Research Conversation with Agent Visibility (Priority: P1)

As a researcher, I want to have a conversation with an orchestrator that delegates research tasks to specialized agents, so that I can explore scientific topics deeply using my curated arXiv knowledge base rather than noisy web results. While the conversation is ongoing, I want to see in real time what each agent is doing (searching, reading papers, synthesizing) so I understand where the answers come from.

**Why this priority**: This is the core value proposition of the application. Without the research chat and agent visibility, the app has no primary purpose.

**Independent Test**: Can be fully tested by starting a new research session, asking a scientific question, observing agents being dispatched and their progress displayed, then receiving a synthesized answer in the conversation — all without leaving the chat view.

**Acceptance Scenarios**:

1. **Given** the user is on the research chat view, **When** they type a question and send it, **Then** the orchestrator receives the message and begins processing, with a visible indicator that work is in progress.
2. **Given** the orchestrator dispatches agents to search the knowledge base, **When** agents are actively working, **Then** the user sees a real-time panel showing each agent's current task, status (searching, reading, synthesizing), and the papers being consulted.
3. **Given** an agent completes its research task, **When** the result is returned to the orchestrator, **Then** the agent's status updates to "complete" and the orchestrator incorporates the findings into its response.
4. **Given** the orchestrator has synthesized all agent results, **When** the final answer is ready, **Then** it streams into the conversation with citations referencing specific arXiv papers.
5. **Given** a conversation is ongoing, **When** the user asks a follow-up question, **Then** the orchestrator maintains context from prior exchanges and can dispatch new agents as needed.
6. **Given** the user wants to review past research, **When** they open the session list, **Then** they see previous sessions with titles and can resume any session.

---

### User Story 2 - Knowledge Base Management (Priority: P2)

As a researcher, I want to easily manage my arXiv knowledge base by launching paper ingestion jobs, monitoring their progress through extraction, embedding, and knowledge graph insertion, so that I always know the state of my data and can grow my knowledge base on demand.

**Why this priority**: The research chat is only as good as the underlying knowledge base. Users need to populate and monitor it to get value from the chat.

**Independent Test**: Can be fully tested by triggering a paper ingestion job, observing the pipeline stages (extraction, embedding, KG insertion) update in real time, and verifying the paper appears in the knowledge base summary.

**Acceptance Scenarios**:

1. **Given** the user navigates to the knowledge base management view, **When** the page loads, **Then** they see a dashboard showing total papers ingested, papers pending extraction, papers pending embedding, and papers pending KG insertion.
2. **Given** the user wants to ingest new papers, **When** they initiate an ingestion job (by providing arXiv IDs, search queries, or a batch file), **Then** the system queues the papers and shows them in the pending pipeline.
3. **Given** papers are being processed, **When** a paper moves from one pipeline stage to the next, **Then** the dashboard counters update in real time without manual refresh.
4. **Given** a paper fails during processing, **When** the error occurs, **Then** the user sees which paper failed, at which stage, and with what error message, and can retry the failed paper.
5. **Given** the user wants an overview, **When** they look at the dashboard, **Then** they see aggregate statistics and can drill down into individual papers and their processing status.

---

### User Story 3 - System Configuration (Priority: P3)

As a researcher, I want to configure the three LLM roles (knowledge graph extraction, research agents, and orchestrator) and other system settings from within the application, so that I can tune the system to my preferences without editing configuration files.

**Why this priority**: Configuration is important for power users but the app can function with sensible defaults. This is a convenience and control feature.

**Independent Test**: Can be fully tested by navigating to the configuration view, changing the LLM model for the orchestrator role, saving, and verifying the new model is used in the next research session.

**Acceptance Scenarios**:

1. **Given** the user opens the configuration view, **When** the page loads, **Then** they see three distinct LLM configuration sections: Knowledge Graph, Research Agents, and Orchestrator.
2. **Given** the user selects a different model for any LLM role, **When** they save the configuration, **Then** the system validates the configuration and confirms the change.
3. **Given** the user modifies additional settings (e.g., temperature, max tokens, embedding model), **When** they save, **Then** the new settings take effect for subsequent operations.
4. **Given** the user enters an invalid configuration (e.g., unsupported model name), **When** they attempt to save, **Then** the system shows a clear validation error and does not apply the change.

---

### User Story 4 - Navigation and Layout (Priority: P1)

As a researcher, I want a clean, sober, and elegant interface with intuitive navigation between the three main areas (Research Chat, Knowledge Base, Configuration), so that I can focus on my work without interface friction.

**Why this priority**: The navigation structure and layout are foundational — without them, no individual feature is accessible.

**Independent Test**: Can be fully tested by loading the application, navigating between all three views, and verifying each loads correctly with appropriate content.

**Acceptance Scenarios**:

1. **Given** the user opens the application, **When** the app loads, **Then** the research chat view is displayed by default as the primary workspace.
2. **Given** the user is on any view, **When** they use the navigation, **Then** they can switch to any other view without losing state (e.g., an ongoing conversation persists when switching to configuration and back).
3. **Given** the user is on the research chat view, **When** they look at the layout, **Then** the conversation area and the agent activity panel are visible simultaneously without needing to toggle.

---

### Edge Cases

- What happens when an agent fails or times out during a research task? The user sees the agent marked as "failed" with an error summary, and the orchestrator continues with results from successful agents.
- What happens when the knowledge base is empty? The chat view shows a prominent prompt guiding the user to the knowledge base management view to ingest papers first.
- What happens when the connection drops during a conversation? The interface detects the disconnection, shows a reconnection indicator, and automatically resumes the session when connectivity is restored.
- What happens when a large batch of papers is ingested simultaneously? The pipeline dashboard shows progress proportionally and does not freeze or become unresponsive.
- What happens when the user changes LLM configuration mid-conversation? The change applies only to new messages/agent dispatches; the current in-flight operations complete with the previous configuration.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST provide a real-time research chat interface where users send messages and receive orchestrator responses that incorporate agent-gathered research.
- **FR-002**: System MUST display agent activity in real time alongside the conversation, showing each agent's task, status, and referenced papers.
- **FR-003**: System MUST support multiple research sessions with persistence — users can create new sessions, switch between them, and resume previous sessions.
- **FR-004**: System MUST provide a knowledge base dashboard showing aggregate counts for each pipeline stage (total ingested, pending extraction, pending embedding, pending KG insertion).
- **FR-005**: System MUST allow users to launch paper ingestion jobs by providing arXiv identifiers or search criteria.
- **FR-006**: System MUST update pipeline status in real time as papers progress through processing stages.
- **FR-007**: System MUST display individual paper processing errors with stage and error details, and allow retry.
- **FR-008**: System MUST provide a configuration interface with three LLM sections (Knowledge Graph, Research Agents, Orchestrator) allowing model selection and parameter tuning.
- **FR-009**: System MUST validate configuration changes before applying them and show clear error messages for invalid values.
- **FR-010**: System MUST persist all configuration changes so they survive application restarts.
- **FR-011**: System MUST stream orchestrator responses and agent status updates to the interface without requiring manual refresh.
- **FR-012**: System MUST maintain conversation state when the user navigates between views.
- **FR-013**: System MUST handle connection loss gracefully with automatic reconnection and session recovery.
- **FR-014**: Orchestrator responses MUST include citations referencing specific arXiv papers from the knowledge base.

### Key Entities

- **Research Session**: A conversation thread between the user and the orchestrator. Has a title, creation date, message history, and associated agent tasks.
- **Chat Message**: A single message within a session. Can originate from the user or the orchestrator. Orchestrator messages may include citations.
- **Agent Task**: A unit of work dispatched by the orchestrator to a specialized agent. Has a type (search, read, synthesize), status (pending, running, complete, failed), referenced papers, and result summary.
- **Paper**: An arXiv paper in the knowledge base. Has metadata (title, authors, abstract, arXiv ID), and pipeline status (extraction, embedding, KG insertion — each pending, processing, complete, or failed).
- **LLM Configuration**: Settings for one of three LLM roles. Includes model identifier, temperature, max tokens, and role-specific parameters.
- **Pipeline Job**: A batch ingestion request. Contains a set of papers to process and tracks overall progress.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Users can send a research question and receive a sourced answer within 30 seconds for a knowledge base of up to 10,000 papers.
- **SC-002**: Agent activity updates appear in the interface within 1 second of the event occurring on the server.
- **SC-003**: Users can launch a paper ingestion job in under 3 clicks from the knowledge base view.
- **SC-004**: Pipeline status updates reflect on the dashboard within 2 seconds of a stage transition.
- **SC-005**: Users can switch between the three main views in under 1 second with no loss of state.
- **SC-006**: 90% of users can complete their first research session (ask a question, get an answer with citations) without external guidance.
- **SC-007**: Configuration changes take effect within the next operation without requiring application restart.
- **SC-008**: The interface remains responsive (no visible lag or freeze) during batch ingestion of 100+ papers.

## Assumptions

- The application is single-user (the researcher). No multi-user authentication or authorization is needed.
- The existing backend APIs (FastAPI) for orchestrator, agents, knowledge base, and MCP tools are available or will be developed in parallel. This spec covers the user-facing interface.
- The backend provides streaming/push capabilities for real-time updates (the interface consumes these).
- Sensible defaults exist for all three LLM configurations so the app works out-of-the-box before the user configures anything.
- The knowledge base pipeline (extraction, embedding, KG insertion) already exists as backend functionality; this feature provides the management interface.
