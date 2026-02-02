# Feature Specification: AI Research Workspace

**Feature Branch**: `001-ai-research-workspace`
**Created**: 2026-01-31
**Status**: Draft
**Input**: User description: "AI/LLM Research Workspace for autonomous agents with arxiv vector base, research room, and pilot UI"

## Clarifications

### Session 2026-01-31

- Q: How should agents identify themselves when interacting with the research room? → A: Self-declared identity — agents pass a unique string ID in each request, auto-created on first use (no registration).
- Q: Should research room items support deduplication or similarity detection for near-duplicate ideas? → A: No dedup, but surface similar existing items when posting (non-blocking suggestion).
- Q: What level of observability should the system provide? → A: Full observability — structured logs, metrics endpoint, and health checks with detailed component status.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Agent Retrieves Research Knowledge (Priority: P1)

An autonomous agent working on an AI/LLM research task queries the knowledge base to find relevant papers, techniques, benchmarks, and results. The agent receives semantically rich, well-structured results that include extracted entities (models, benchmarks, metrics, techniques) so it can quickly understand the state of the art on any topic without reading full papers.

**Why this priority**: This is the foundation — without reliable, complete knowledge retrieval, no other feature (brainstorming, experimentation) can work. The arxiv vector base is already partially implemented (~48% extracted, ~2% embedded) and must be completed and optimized for agent consumption.

**Independent Test**: Can be tested by having an agent issue semantic queries (e.g., "What are the latest advances in mixture-of-experts architectures?") and verifying results contain relevant papers with extracted entities, metrics, and contribution types.

**Acceptance Scenarios**:

1. **Given** 9,500+ papers in the database, **When** an agent queries "state-of-the-art on MMLU benchmark", **Then** results include papers with MMLU benchmark results, ranked by relevance, with extracted metrics and model names.
2. **Given** a paper has been synced and extracted, **When** an agent requests details on a specific paper, **Then** it receives structured metadata, hierarchical chunks (summary/section/atomic), and all extracted entities.
3. **Given** the pipeline has run, **When** an agent searches for papers by technique (e.g., "LoRA"), **Then** results are filtered to chunks where that technique is a core contribution, not just a passing mention.
4. **Given** a new batch of papers is published on arXiv, **When** the sync pipeline runs, **Then** new papers are fetched, extracted, enriched with entities, embedded, and searchable within one pipeline cycle.

---

### User Story 2 - Agents Collaborate in Research Room (Priority: P2)

Multiple autonomous agents share a persistent research space where they can post ideas, hypotheses, experiment proposals, and results. An agent can propose a research direction, another can critique it, a third can run an experiment and report back. All interactions are stored and searchable so agents can build on prior discussions.

**Why this priority**: This is the core collaborative intelligence feature. Once agents can access knowledge (P1), they need a structured space to reason collectively about it.

**Independent Test**: Can be tested by having two agents: Agent A posts a research idea referencing papers from the knowledge base, Agent B retrieves it, adds a critique, and proposes an experiment. Both contributions are persisted and retrievable.

**Acceptance Scenarios**:

1. **Given** the research room exists, **When** an agent posts a new idea with references to arxiv papers, **Then** the idea is stored with its metadata (author agent, timestamp, referenced papers, tags) and is immediately searchable.
2. **Given** an idea exists in the research room, **When** another agent adds a response (critique, extension, experiment proposal), **Then** the response is linked to the original idea as a thread, preserving conversation structure.
3. **Given** an agent has run an experiment, **When** it posts results back to the research room, **Then** results include structured data (metrics, comparisons, conclusions) linked to the original idea and any referenced papers.
4. **Given** many ideas and results exist, **When** an agent searches the research room for "attention mechanism alternatives", **Then** it finds relevant ideas, discussions, and experiment results ranked by relevance.

---

### User Story 3 - Agent Conducts Independent Experiment (Priority: P3)

An agent takes an idea from the research room, designs and executes an experiment autonomously (e.g., comparing techniques, analyzing paper trends, testing hypotheses on the knowledge base), and reports structured results back to the research room.

**Why this priority**: Experiments are the output-producing stage of the research workflow. This depends on both knowledge access (P1) and the research room (P2) being functional.

**Independent Test**: Can be tested by triggering an experiment task (e.g., "Compare LoRA vs QLoRA results across all papers in the knowledge base") and verifying the agent produces a structured result document with data, analysis, and conclusions.

**Acceptance Scenarios**:

1. **Given** an experiment proposal exists in the research room, **When** an agent claims the experiment, **Then** the experiment is marked as "in progress" with the agent's identity and start time.
2. **Given** an agent is running an experiment, **When** it queries the knowledge base for data, **Then** it can perform complex queries (e.g., "all papers comparing model X vs model Y on benchmark Z") and receive structured, filterable results.
3. **Given** an experiment is complete, **When** the agent posts results, **Then** results are stored as a structured artifact (hypothesis, methodology, data, findings, conclusions) linked to the original proposal.
4. **Given** multiple experiments have been completed on related topics, **When** an agent queries for experiment history, **Then** it can see the progression of ideas and results over time.

---

### User Story 4 - Human Pilots the Workspace via UI (Priority: P4)

A human researcher uses a web interface to monitor agent activity, browse the knowledge base, view research room discussions, trigger pipelines, and steer agent research directions. The UI provides dashboards for knowledge base status, active research threads, experiment progress, and results.

**Why this priority**: The UI is a control/monitoring layer. The system must work headlessly for agents first (P1-P3). The UI adds human oversight and steering capability.

**Independent Test**: Can be tested by opening the UI, viewing knowledge base statistics, browsing recent research room threads, and manually triggering a paper sync.

**Acceptance Scenarios**:

1. **Given** the UI is running, **When** a human opens the dashboard, **Then** they see knowledge base stats (papers count, extraction/embedding progress, recent syncs), active research threads, and experiment status.
2. **Given** the research room has activity, **When** a human browses threads, **Then** they see idea threads with agent contributions, referenced papers (clickable), and experiment results with visualizations.
3. **Given** the human wants to steer research, **When** they create a new research directive (e.g., "Focus on efficient fine-tuning methods for small models"), **Then** it appears as a high-priority item in the research room for agents to pick up.
4. **Given** the knowledge base pipeline needs attention, **When** the human triggers a sync/extract/embed operation from the UI, **Then** the operation runs and progress is visible in real-time.

---

### Edge Cases

- What happens when an agent queries the knowledge base during an active sync/extract/embed pipeline? The system must handle concurrent read/write gracefully.
- How does the system handle duplicate or near-duplicate ideas posted to the research room by different agents? The system surfaces similar existing items as non-blocking suggestions when posting; it does not block or reject duplicates.
- What happens when an experiment fails mid-execution (agent crash, resource exhaustion)? The experiment state must be recoverable.
- How does the system handle conflicting experiment results on the same topic from different agents?
- What happens when the knowledge base has gaps (papers not yet extracted/embedded) and an agent query could be affected by missing data? The system should indicate completeness confidence.

## Requirements *(mandatory)*

### Functional Requirements

**Part 1: Knowledge Base Completion**

- **FR-001**: System MUST complete extraction of all pending papers through the existing pipeline with hierarchical chunking and entity extraction.
- **FR-002**: System MUST complete embedding of all extracted papers into the vector store.
- **FR-003**: System MUST provide an agent-friendly query interface that supports semantic search, entity-based filtering (by model, benchmark, technique, contribution type), date range filtering, and category filtering.
- **FR-004**: System MUST return search results with confidence/completeness indicators (e.g., "results based on 48% of papers extracted").
- **FR-005**: System MUST support automated scheduled syncing of new arXiv papers and automatic processing through the full pipeline (sync → extract → embed).
- **FR-006**: System MUST expose knowledge base capabilities via both REST API and MCP server for agent consumption.
- **FR-007**: System MUST support complex queries combining multiple filters (e.g., "core contributions using LoRA on MMLU benchmark published after 2025-06").

**Part 2: Research Room**

- **FR-010**: System MUST provide a persistent research room where agents can create, read, update, and search research items (ideas, critiques, experiment proposals, results).
- **FR-011**: Each research item MUST have structured metadata: author agent ID, timestamp, type (idea/critique/proposal/result/directive), status, tags, and references to arxiv papers.
- **FR-012**: System MUST support threaded conversations — research items can be linked as responses to parent items, forming discussion trees.
- **FR-013**: System MUST provide semantic search over research room content, allowing agents to find relevant prior ideas and results.
- **FR-014**: System MUST store research room data in a searchable database with vector embeddings for semantic retrieval.
- **FR-015**: System MUST support structured experiment results with fields for hypothesis, methodology, data/metrics, findings, and conclusions.
- **FR-016**: System MUST track experiment lifecycle: proposed → claimed → in_progress → completed/failed.
- **FR-017**: System MUST expose research room capabilities via both REST API and MCP server.
- **FR-018**: When an agent creates a new research item, the system MUST return a list of similar existing items (by semantic similarity) as non-blocking suggestions, to help agents avoid redundant work.

**Part 3: Pilot UI**

- **FR-020**: System MUST provide a web-based user interface accessible via browser.
- **FR-021**: UI MUST display a dashboard with knowledge base statistics, pipeline status, recent research room activity, and active experiments.
- **FR-022**: UI MUST allow browsing and searching the knowledge base (papers, chunks, entities).
- **FR-023**: UI MUST allow browsing research room threads with full conversation history and linked papers.
- **FR-024**: UI MUST allow humans to create research directives that appear in the research room.
- **FR-025**: UI MUST allow triggering pipeline operations (sync, extract, embed) and showing real-time progress.
- **FR-026**: UI MUST display experiment results with structured data and basic visualizations (tables, charts for metrics).

**Part 4: Observability**

- **FR-030**: System MUST produce structured logs (JSON format) for all pipeline operations (sync, extract, embed) with progress events, durations, and error details.
- **FR-031**: System MUST log all agent activity in the research room (item creation, experiment lifecycle transitions) as queryable events.
- **FR-032**: System MUST expose a metrics endpoint providing current pipeline status, queue depths, processing rates, and error counts.
- **FR-033**: System MUST expose a health check endpoint with detailed component status (database connectivity, vector store availability, embedding model readiness, pipeline worker state).

### Key Entities

- **Paper**: An arXiv research paper with metadata, extracted text, entities, and embeddings. Already exists in the system.
- **Chunk**: A segment of a paper at summary/section/atomic level with extracted entities. Already exists (v2).
- **Research Item**: A contribution to the research room — can be an idea, critique, experiment proposal, experiment result, or human directive. Has author, timestamp, type, status, tags, parent reference (for threads), and paper references.
- **Experiment**: A structured research task with lifecycle tracking. Has a proposal (linked research item), claimed agent, status, start/end times, and a result (linked research item with structured findings).
- **Agent**: An autonomous agent identity, self-declared via a unique string ID passed on each request. Auto-created on first use (no pre-registration required). Agents are the primary actors in the research room and experiment system.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of synced papers are extracted and embedded within one pipeline cycle (no perpetual backlog).
- **SC-002**: Agents can retrieve relevant papers for any AI/LLM topic with results returned in under 5 seconds, with at least 80% of top-10 results being topically relevant.
- **SC-003**: Research room supports at least 50 concurrent agent interactions (reads and writes) without data loss or corruption.
- **SC-004**: An agent can complete a full research cycle (query knowledge base → post idea → propose experiment → report results) with all artifacts persisted and retrievable.
- **SC-005**: Human users can view the current state of all research activity and knowledge base status from the UI within 3 clicks of opening the application.
- **SC-006**: New arXiv papers published today are searchable in the knowledge base by the next scheduled sync cycle.
- **SC-007**: All research room items are semantically searchable — searching for a concept returns relevant ideas and results even if exact keywords differ.

## Assumptions

- The existing arXiv pipeline (sync, extract, embed) is functionally correct and only needs to be run to completion, not redesigned.
- Autonomous agents interact via API/MCP — they are external processes, not built into this system.
- The Qwen3-Embedding-0.6B model is sufficient for both paper chunks and research room content embeddings.
- SQLite is adequate for the research room database at the expected scale (hundreds to low thousands of research items).
- The system runs on a single machine with GPU access for extraction and embedding.
- Human users of the UI are researchers with technical background — the UI prioritizes information density over simplicity.

## Scope Boundaries

**In Scope**:
- Completing the existing arxiv knowledge base pipeline
- Building the research room data layer and API
- Building the pilot UI for monitoring and steering
- MCP server extensions for research room tools

**Out of Scope**:
- Building the autonomous agents themselves (they are external consumers)
- Natural language generation for agent responses
- Multi-machine distributed deployment
- User authentication/authorization (single-user/team assumption for pilot)
- Mobile interface
