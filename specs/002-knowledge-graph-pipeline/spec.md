# Feature Specification: Knowledge Graph Pipeline

**Feature Branch**: `002-knowledge-graph-pipeline`
**Created**: 2026-01-31
**Status**: Draft
**Input**: User description: "Transform the existing flat chunk-based extraction/embedding pipeline into a Knowledge Graph system with LLM-structured extraction, typed nodes and edges, hierarchical cluster summaries with gap detection, and agent-friendly query tools."

## User Scenarios & Testing *(mandatory)*

### User Story 1 — Agent Explores a Research Domain (Priority: P1) 🎯 MVP

An AI research agent receives a broad topic like "Mixture of Experts efficiency." Instead of getting raw text chunks, the agent queries the knowledge graph and receives a structured research landscape: relevant concept clusters with summaries, key methods and their relationships, quantitative results, and — crucially — identified gaps and open questions. The agent can then drill down into specific nodes, traverse relationships, and access source evidence chunks when needed.

**Why this priority**: This is the core value proposition. Without structured knowledge navigation, agents drown in irrelevant chunks and cannot efficiently identify what matters in a research domain.

**Independent Test**: Query `explore_domain("mixture of experts efficiency")` and verify the response includes: at least one cluster summary, methods with typed relationships (IMPROVES, EXTENDS, etc.), quantitative results, and at least one identified gap or open question.

**Acceptance Scenarios**:

1. **Given** a knowledge graph built from 50+ MoE-related papers, **When** an agent calls `explore_domain("MoE routing strategies")`, **Then** the response contains cluster summaries, key methods with relationships, and identified research gaps.
2. **Given** a knowledge node for "Expert Choice Routing", **When** an agent calls `get_knowledge_node(node_id)`, **Then** the response includes the node description, all typed edges (IMPROVES, USES, COMPARES, etc.), source papers, and linked evidence chunks.
3. **Given** a research landscape query, **When** the agent calls `traverse_graph(start_node, ["IMPROVES", "EXTENDS"], depth=2)`, **Then** the response returns all connected nodes within 2 hops along those relation types.
4. **Given** two methods that each improve a concept, **When** the agent calls `compare_methods([method_a_id, method_b_id])`, **Then** the response includes a structured comparison: benchmarks, advantages, limitations, and results for each.

---

### User Story 2 — Knowledge Graph is Built from Papers (Priority: P1)

When papers are processed through the pipeline, an LLM analyzes each paper's markdown to extract structured knowledge: claims, methods, quantitative results, inter-paper relations, limitations, and future research directions. These are stored as typed nodes and edges in a knowledge graph, with automatic deduplication — when a new paper mentions an existing concept or method, it enriches the existing node rather than creating a duplicate.

**Why this priority**: Without the extraction and graph construction, no other story can function. This is the foundational data pipeline.

**Independent Test**: Process a single paper through the KG extraction pipeline, verify it produces nodes (methods, concepts, results) and edges (IMPROVES, USES, etc.) with correct types and descriptions. Process a second paper mentioning the same method and verify the existing node is enriched (not duplicated).

**Acceptance Scenarios**:

1. **Given** a paper with markdown extraction completed, **When** the KG extraction runs, **Then** the system creates concept, method, result, and limitation nodes with descriptions and source paper references.
2. **Given** a paper that proposes method X improving on method Y, **When** the KG extraction runs, **Then** an IMPROVES edge is created from node X to node Y with a description and confidence score.
3. **Given** an existing "Mixture of Experts" concept node, **When** a new paper mentioning MoE is processed, **Then** the existing node is enriched (paper added to source_paper_ids, aliases updated) rather than a duplicate node being created.
4. **Given** a paper with quantitative results, **When** the KG extraction runs, **Then** result nodes include benchmark, metric, value, and comparison baselines.
5. **Given** a paper's "Future Work" section mentions a research direction, **When** the KG extraction runs, **Then** a future_direction node is created with source paper reference.

---

### User Story 3 — Agent Discovers Research Gaps (Priority: P2)

An agent working on a specific research direction can ask the system to identify gaps: unexplored combinations of techniques, results that only exist at small scale, contradictions between papers without resolution, and future directions mentioned in papers but never followed up. These gaps are detected both from explicit paper content (limitations, future work sections) and from structural analysis of the knowledge graph topology.

**Why this priority**: Gap detection is what transforms the system from a search engine into a research assistant. However, it depends on a well-populated graph (US1, US2), hence P2.

**Independent Test**: Build a graph from 20+ papers in a sub-domain, call `find_gaps("topic")`, and verify at least one gap is returned with type, description, evidence, and related nodes.

**Acceptance Scenarios**:

1. **Given** two methods that each improve the same concept but have no edge between them, **When** an agent calls `find_gaps(topic, gap_types=["combination"])`, **Then** the system identifies the unexplored combination as a gap with evidence from both methods.
2. **Given** a future direction mentioned in a paper 12+ months ago with no subsequent paper building on it, **When** gap detection runs, **Then** it is flagged as a stale direction with age and source paper.
3. **Given** two papers with a CONTRADICTS edge and no resolution paper, **When** gap detection runs, **Then** the contradiction is flagged as an open research question with both papers as evidence.
4. **Given** a result that only has evidence at a specific scale (e.g., models under 10B parameters), **When** gap detection runs, **Then** it is flagged as a scaling gap.

---

### User Story 4 — Clusters Provide Research Overviews (Priority: P2)

Knowledge graph nodes are automatically clustered by semantic similarity into research sub-domains (e.g., "MoE Routing Strategies", "MoE Load Balancing"). Each cluster has an LLM-generated summary that includes key findings, active research directions, and open questions. Clusters form a 2-level hierarchy: domains and sub-domains. New papers are incrementally assigned to existing clusters or trigger new cluster creation.

**Why this priority**: Clusters provide the "Level 1" navigation that lets agents quickly orient themselves. Depends on graph population (US2).

**Independent Test**: After building a graph from 50+ papers, run clustering and verify clusters are created with summaries containing key_findings and open_questions. Verify a new paper's nodes are assigned to the nearest existing cluster.

**Acceptance Scenarios**:

1. **Given** 100+ concept and method nodes in the graph, **When** clustering runs, **Then** semantically related nodes are grouped into clusters with descriptive names.
2. **Given** a cluster of nodes, **When** summary generation runs, **Then** the cluster has a summary, key_findings list, and open_questions list.
3. **Given** populated clusters, **When** a new paper introduces a method node, **Then** the node is assigned to the nearest cluster by semantic similarity, or a new cluster is created if no cluster is close enough.
4. **Given** a cluster exceeds a size threshold, **When** clustering runs, **Then** the cluster is subdivided into sub-clusters with a parent-child relationship.

---

### User Story 5 — Pipeline Processes Papers End-to-End (Priority: P3)

The existing pipeline (sync → extract → embed) is extended with two new stages: KG extraction and clustering. An operator can trigger the full pipeline or individual stages. The system tracks KG processing status per paper and supports batch reprocessing of existing papers with resume capability.

**Why this priority**: Pipeline integration is operational plumbing. Core functionality (US1-US4) can be tested with direct service calls.

**Independent Test**: Trigger a pipeline run with `operations=["kg_extract", "cluster"]`, verify papers are processed and clusters are generated with progress reporting.

**Acceptance Scenarios**:

1. **Given** papers with extraction completed but KG not yet built, **When** the `kg_extract` pipeline operation runs, **Then** each paper's knowledge is extracted and the paper's KG status is updated.
2. **Given** a batch of 100 papers to reprocess, **When** the reprocessing runs, **Then** it processes papers with progress reporting and can be resumed if interrupted.
3. **Given** KG extraction is complete for all papers, **When** the `cluster` pipeline operation runs, **Then** nodes are clustered and summaries are generated.

---

### Edge Cases

- What happens when the LLM produces invalid or hallucinated relations (e.g., linking to a non-existent paper)? → Relations with unresolvable references are stored with low confidence and flagged.
- What happens when two nodes have embedding similarity > 0.85 but are genuinely different concepts (e.g., "attention" in NLP vs. cognitive science)? → Node type and source paper categories serve as additional deduplication signals.
- What happens when a paper has no extractable methods or results (e.g., survey papers)? → Survey papers produce primarily relation edges (COMPARES, BUILDS_ON) and concept nodes, with no result nodes. This is valid.
- What happens when the LLM provider is unavailable during pipeline runs? → Papers that fail KG extraction are marked as `kg_status=failed` and can be retried.
- What happens when clustering produces a single giant cluster? → The distance threshold is configurable; oversized clusters trigger automatic sub-clustering.
- What happens when a paper's markdown quality is too poor for LLM extraction? → The extractor validates output quality (minimum number of nodes extracted) and marks low-quality extractions for manual review.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST extract structured knowledge from paper markdown using an LLM, producing claims, methods, results, relations, limitations, and future directions per paper.
- **FR-002**: System MUST store knowledge as typed nodes (concept, method, result, limitation, future_direction, dataset, metric) in a persistent graph structure.
- **FR-003**: System MUST store typed directed relationships between nodes (IMPROVES, EXTENDS, CONTRADICTS, COMPARES, USES, BUILDS_ON, MOTIVATED_BY, EVALUATED_ON, ACHIEVES) with descriptions and confidence scores. All edges are stored regardless of confidence; queries default to filtering edges with confidence ≥ 0.5, overridable by the caller.
- **FR-004**: System MUST deduplicate nodes by combining embedding similarity (threshold > 0.85) with alias matching, merging new information into existing nodes rather than creating duplicates.
- **FR-005**: System MUST support graph traversal queries with configurable relation type filters and depth limits.
- **FR-006**: System MUST cluster knowledge nodes into a 2-level hierarchy (domains → sub-domains) based on semantic similarity.
- **FR-007**: System MUST generate LLM summaries for each cluster including key findings and open research questions. Summaries are regenerated when a cluster's node count changes by ≥ 20% since the last generation.
- **FR-008**: System MUST detect research gaps from four sources: unexplored technique combinations, scaling gaps, unresolved contradictions, and stale future directions.
- **FR-009**: System MUST support both local LLM models and remote API providers for all LLM-dependent operations, configurable without code changes.
- **FR-010**: System MUST track KG processing status per paper (pending, completed, failed) and support batch reprocessing with resume capability.
- **FR-011**: System MUST extend the existing pipeline with `kg_extract` and `cluster` operations, runnable individually or as part of the full pipeline.
- **FR-012**: System MUST provide agent-facing tools for domain exploration, graph traversal, gap detection, method comparison, and evidence retrieval.
- **FR-013**: System MUST provide REST API endpoints for all knowledge graph operations.
- **FR-014**: System MUST embed knowledge nodes and cluster summaries for semantic search.
- **FR-015**: System MUST incrementally assign new nodes to existing clusters without requiring full re-clustering.
- **FR-016**: System MUST store evidence links from nodes and edges back to source text chunks.
- **FR-017**: System MUST handle extraction failures gracefully, marking papers as failed and allowing retry without reprocessing successful papers.

### Key Entities

- **Knowledge Node**: A concept, method, result, limitation, future direction, dataset, or metric extracted from papers. Has a name, description, aliases, source papers, properties, and cluster membership.
- **Knowledge Edge**: A typed, directed relationship between two nodes. Has a relation type, description, confidence score, source paper, and evidence chunk references.
- **Knowledge Cluster**: A group of semantically related nodes forming a research sub-domain. Has a name, LLM-generated summary, key findings, open questions, and optional parent cluster for hierarchy.
- **Paper Knowledge**: The structured extraction output for a single paper — the intermediate representation before graph integration.

## Clarifications

### Session 2026-01-31

- Q: How do KG tools coexist with existing chunk-based search? → A: KG tools are additive; existing search stays unchanged. Agents choose which to use based on need.
- Q: How to handle low-confidence LLM-extracted edges? → A: Store all edges with confidence scores; queries default to ≥ 0.5 filter, overridable by agents.
- Q: When should cluster summaries be refreshed? → A: When a cluster's node count changes by ≥ 20% since last summary generation.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Agents exploring a research domain receive structured overviews (clusters, methods, gaps) instead of raw text chunks — verified by the response containing at least 3 distinct information types (cluster summaries, relationship graphs, identified gaps).
- **SC-002**: Node deduplication correctly merges at least 80% of duplicate mentions across papers, measured by sampling 50 common concepts and verifying merge accuracy.
- **SC-003**: Gap detection identifies at least 1 actionable research gap per cluster of 10+ nodes, verified by manual review.
- **SC-004**: Cluster summaries accurately represent the research sub-domain they cover — verified by domain expert review of 10 sampled clusters.
- **SC-005**: Full KG extraction pipeline processes papers at a sustainable rate (at least 50 papers/hour with API provider, at least 10 papers/hour with local model).
- **SC-006**: Graph traversal queries return results within 2 seconds for graphs with up to 100,000 nodes.
- **SC-007**: Agents using KG tools can identify relevant research gaps for a given topic in under 3 tool calls, compared to the current approach requiring 10+ search iterations.

### Assumptions

- Knowledge graph tools are additive — existing chunk-based search tools (search_papers, advanced_search, etc.) remain fully available and unchanged. Agents choose the appropriate tool based on their need: quick factual lookups use chunk search, research exploration uses KG tools.

- The existing PDF-to-markdown extraction (Docling) provides sufficient text quality for LLM-based knowledge extraction.
- Papers in the knowledge base are primarily ML/AI research papers with standard structure (abstract, methods, results, related work, conclusion).
- A 3B parameter local model can perform adequate structured extraction for most papers, with API models available for higher quality when needed.
- The arXiv paper corpus grows at a manageable rate (~50-200 papers/week) such that incremental processing is sufficient.
- The existing embedding model (1024-dim) provides adequate semantic resolution for node deduplication and cluster assignment.
