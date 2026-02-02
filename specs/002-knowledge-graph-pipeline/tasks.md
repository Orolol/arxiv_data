# Tasks: Knowledge Graph Pipeline

**Input**: Design documents from `/specs/002-knowledge-graph-pipeline/`
**Prerequisites**: plan.md (required), spec.md (required), research.md, data-model.md

**Tests**: No test framework per project conventions. Manual validation + syntax checks.

**Organization**: Tasks grouped by user story. US2 (graph building) is foundational — US1/US3/US4 depend on it.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., US1, US2, US3)
- Include exact file paths in descriptions

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Dependencies, configuration, data models, LLM provider abstraction

- [x] T001 Add litellm, instructor, scikit-learn dependencies to pyproject.toml
- [x] T002 [P] Add LLM provider settings (llm_provider, llm_model, llm_api_key, llm_base_url, llm_max_tokens) to config/settings.py
- [x] T003 [P] Create KG data models (NodeType, RelationType enums; KGNode, KGEdge, KGCluster dataclasses; PaperKnowledge, ExtractedClaim, ExtractedMethod, ExtractedResult, ExtractedRelation pydantic models) in src/models/kg_models.py
- [x] T004 Create LLM provider abstraction (LLMProvider ABC, LocalProvider with transformers+outlines, APIProvider with litellm+instructor, get_llm_provider factory) in src/services/llm_provider.py

**Checkpoint**: Foundation ready — models, settings, LLM provider available

---

## Phase 2: Storage Layer (Blocking Prerequisites)

**Purpose**: KG tables in SQLite and LanceDB — MUST complete before any user story

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

- [x] T005 Add kg_nodes table (with FTS5 on name+description, indexes on node_type and cluster_id), kg_edges table (indexes on source_node_id, target_node_id, relation_type, source_paper_id), kg_clusters table (index on parent_cluster_id), kg_status column on papers table, plus all CRUD operations (insert_kg_node, get_kg_node, update_kg_node, search_kg_nodes_fts, get_kg_nodes_by_type, get_kg_nodes_by_paper, get_kg_nodes_by_cluster, insert_kg_edge, get_edges_for_node, get_edges_between, insert_kg_cluster, get_kg_cluster, update_kg_cluster, get_subclusters, traverse_graph with recursive CTE, get_kg_stats, get_papers_by_kg_status) in src/storage/database.py
- [x] T006 [P] Add KGNodeVector and KGClusterVector LanceDB models, kg_node_vectors and kg_cluster_vectors tables, with methods (add_kg_node, search_kg_nodes, get_all_kg_node_vectors, add_kg_cluster, search_kg_clusters) in src/storage/vector_store.py

**Checkpoint**: Storage layer ready — all KG tables and vector stores operational

---

## Phase 3: User Story 2 — Knowledge Graph Built from Papers (Priority: P1)

**Goal**: LLM extracts structured knowledge from papers → nodes + edges stored in graph with deduplication

**Independent Test**: Process a single paper through KG extraction, verify nodes and edges created. Process a second paper mentioning the same method, verify dedup (enrichment, not duplication).

### Implementation for User Story 2

- [x] T007 [US2] Create knowledge extractor (KnowledgeExtractor class with extract method: Call 1 abstract+intro+conclusion → claims/methods/relations/limitations/future_directions; Call 2 results/experiments → quantitative results with baselines; Call 3 optional related work → inter-paper relations; section splitting reusing PDFExtractor.SECTION_PATTERNS; pydantic validation) in src/extractors/knowledge_extractor.py
- [x] T008 [US2] Create KG service (build_from_paper: extract → create/merge nodes → create edges → update kg_status; _create_or_merge_node with dedup by embedding cosine>0.85 + alias matching + node_type guard; traverse with configurable relation_types and max_depth; search_nodes; get_node_with_relations returning node + edges + neighbors) in src/services/kg_service.py

**Checkpoint**: US2 complete — papers can be processed into knowledge graph with dedup

---

## Phase 4: User Story 4 — Clusters Provide Research Overviews (Priority: P2)

**Goal**: Nodes clustered into 2-level hierarchy with LLM-generated summaries containing key_findings and open_questions

**Independent Test**: After graph from 50+ papers, run clustering → verify clusters created with summaries. Verify new paper's nodes assigned to nearest cluster.

### Implementation for User Story 4

- [x] T009 [US4] Create cluster service (cluster_nodes with AgglomerativeClustering cosine distance configurable threshold; 2-level hierarchy domains→sub-domains; generate_cluster_summary via LLM with key_findings + open_questions; assign_to_cluster for incremental assignment; refresh_summaries with 20% node_count change threshold; last_summary_node_count tracking) in src/services/cluster_service.py

**Checkpoint**: US4 complete — nodes are clustered with LLM summaries

---

## Phase 5: User Story 3 — Agent Discovers Research Gaps (Priority: P2)

**Goal**: Detect unexplored combinations, scaling gaps, contradictions, stale future directions

**Independent Test**: Build graph from 20+ papers, call find_gaps("topic"), verify at least one gap returned with type, description, evidence, related nodes.

### Implementation for User Story 3

- [x] T010 [US3] Create gap detector (detect_combination_gaps: methods improving same concept but never combined; detect_scaling_gaps: results only at small scale; detect_contradiction_opportunities: CONTRADICTS edges without resolution; detect_stale_directions: future_direction nodes older than N months never followed up; find_gaps unified entry point with topic and gap_types filters) in src/services/gap_detector.py

**Checkpoint**: US3 complete — gap detection operational

---

## Phase 6: User Story 1 — Agent Explores a Research Domain (Priority: P1) 🎯 MVP

**Goal**: Agent-facing MCP tools and API endpoints for 3-level navigation: clusters → graph → evidence

**Independent Test**: Call explore_domain("mixture of experts efficiency") → verify response includes cluster summaries, methods with relationships, and gaps.

### Implementation for User Story 1

- [x] T011 [P] [US1] Add MCP tools (explore_domain, get_research_landscape, get_knowledge_node, traverse_graph, find_gaps, compare_methods, get_evidence) in src/mcp/server.py
- [x] T012 [P] [US1] Add REST API endpoints (GET /kg/nodes, GET /kg/nodes/{id}, POST /kg/traverse, GET /kg/clusters, GET /kg/clusters/{id}, POST /kg/gaps, POST /kg/compare, POST /kg/build) in src/api/main.py

**Checkpoint**: US1 complete — agents can explore domains, traverse graph, find gaps via MCP and API

---

## Phase 7: User Story 5 — Pipeline Processes Papers End-to-End (Priority: P3)

**Goal**: Extend pipeline with kg_extract and cluster operations; batch reprocessing with resume

**Independent Test**: Trigger pipeline with operations=["kg_extract", "cluster"], verify papers processed and clusters generated.

### Implementation for User Story 5

- [x] T013 [US5] Add kg_extract and cluster operations (_run_kg_extract: papers where extraction_status=completed, kg_status=pending → kg_service.build_from_paper; _run_cluster: cluster_service.cluster_nodes + generate summaries; full pipeline: sync→extract→embed→kg_extract→cluster) in src/services/pipeline_service.py
- [x] T014 [US5] Create batch reprocessing script (query papers extraction_status=completed kg_status=pending; batch LLM extraction with tqdm progress; rate limiting for API; resume capability skip already processed; final clustering + summary generation) in scripts/reprocess_kg.py

**Checkpoint**: US5 complete — full pipeline operational with batch reprocessing

---

## Phase 8: Polish & Cross-Cutting Concerns

**Purpose**: Validation, syntax checks, end-to-end verification

- [x] T015 Syntax check all new/modified files with python -c "import ast; ast.parse(open(f).read())"
- [x] T016 Import validation: verify all new modules importable (kg_models, llm_provider, knowledge_extractor, kg_service, cluster_service, gap_detector)
- [x] T017 End-to-end validation: build graph for a paper, verify nodes/edges created, run clustering, verify summaries, call explore_domain MCP tool

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: No dependencies — start immediately
- **Phase 2 (Storage)**: Depends on Phase 1 (T003 models needed for table definitions)
- **Phase 3 (US2)**: Depends on Phase 2 (storage layer must exist)
- **Phase 4 (US4)**: Depends on Phase 3 (needs populated nodes to cluster)
- **Phase 5 (US3)**: Depends on Phase 3 (needs graph for gap detection)
- **Phase 6 (US1)**: Depends on Phases 3+4+5 (exposes all services via MCP/API)
- **Phase 7 (US5)**: Depends on Phases 3+4 (pipeline calls kg_service + cluster_service)
- **Phase 8 (Polish)**: Depends on all previous phases

### User Story Dependencies

- **US2 (P1)**: Foundational — all other stories depend on this
- **US4 (P2)**: Depends on US2 (needs nodes to cluster)
- **US3 (P2)**: Depends on US2 (needs graph for gap detection); can run parallel with US4
- **US1 (P1)**: Depends on US2+US3+US4 (exposes all functionality)
- **US5 (P3)**: Depends on US2+US4 (pipeline calls both services)

### Parallel Opportunities

- T002 + T003: settings and models (different files)
- T005 + T006: SQLite and LanceDB (different files)
- T009 + T010: cluster_service and gap_detector (different files, both depend only on US2)
- T011 + T012: MCP tools and API endpoints (different files)

---

## Parallel Example: Phase 1

```bash
# After T001 (deps installed), launch in parallel:
Task: "Add LLM settings to config/settings.py"        # T002
Task: "Create KG data models in src/models/kg_models.py" # T003
```

## Parallel Example: Phase 2

```bash
# Launch storage tasks in parallel:
Task: "Add KG tables to src/storage/database.py"       # T005
Task: "Add KG vectors to src/storage/vector_store.py"   # T006
```

## Parallel Example: Phases 4+5

```bash
# After US2 complete, launch in parallel:
Task: "Create cluster_service in src/services/cluster_service.py" # T009
Task: "Create gap_detector in src/services/gap_detector.py"       # T010
```

---

## Implementation Strategy

### MVP First (US2 → US1)

1. Complete Phase 1: Setup (T001-T004)
2. Complete Phase 2: Storage (T005-T006)
3. Complete Phase 3: US2 — graph building (T007-T008)
4. Complete Phases 4+5: US4+US3 — clusters + gaps (T009-T010)
5. Complete Phase 6: US1 — agent tools (T011-T012)
6. **STOP and VALIDATE**: Test explore_domain, traverse_graph, find_gaps
7. Complete Phase 7: US5 — pipeline (T013-T014)
8. Complete Phase 8: Polish (T015-T017)

### Incremental Delivery

1. Setup + Storage → Foundation ready
2. US2 → Papers produce knowledge graphs → Validate dedup
3. US4 + US3 → Clusters and gaps → Validate summaries
4. US1 → Agents can explore → Demo MVP
5. US5 → Pipeline automation → Production ready

---

## Notes

- No test framework — validation via syntax checks + manual testing
- [P] tasks = different files, no dependencies
- US2 is the true foundational story (graph building), not US1 (which is the query layer)
- Total: 17 tasks across 8 phases
- 7 new files, 7 modified files
