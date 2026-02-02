# Tasks: Knowledge Graph UI

**Input**: Design documents from `/specs/003-kg-ui/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md

## Format: `[ID] [P?] [Story] Description`
- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to

## Phase 1: Setup (Shared Infrastructure)

- [x] T001 Add "Knowledge Graph" nav link to src/ui/templates/base.html
- [x] T002 [P] Add KG badge CSS styles to src/ui/static/styles.css
- [x] T003 [P] Fix get_all_kg_nodes to accept node_types filter in src/storage/database.py
- [x] T004 Add KGService and GapDetector service accessors to src/ui/routes.py

**Checkpoint**: Infrastructure ready for KG pages

## Phase 2: User Story 1 - Browse and Search Nodes (P1) MVP

**Goal**: Researchers can browse, search, and filter KG nodes
**Independent Test**: Navigate to /ui/kg/nodes, verify list loads, search works, type filter works

- [x] T005 [US1] Add kg_nodes route handler (GET /ui/kg/nodes) to src/ui/routes.py
- [x] T006 [US1] Create node list template src/ui/templates/kg/nodes.html

**Checkpoint**: Node browsing and search functional

## Phase 3: User Story 2 - Node Detail with Relationships (P1)

**Goal**: Researchers can view full node detail with edges and navigate between nodes
**Independent Test**: Click a node, verify detail page shows edges grouped by type, click neighbor navigates

- [x] T007 [US2] Add kg_node_detail route handler (GET /ui/kg/nodes/{node_id}) to src/ui/routes.py
- [x] T008 [US2] Create node detail template src/ui/templates/kg/node.html

**Checkpoint**: Node detail with relationships functional

## Phase 4: User Story 3 - Explore Research Clusters (P2)

**Goal**: Researchers can browse clusters and view detail with summaries, findings, member nodes
**Independent Test**: Navigate to /ui/kg/clusters, click a cluster, verify detail page

- [x] T009 [US3] Add kg_clusters + kg_cluster_detail route handlers to src/ui/routes.py
- [x] T010 [US3] Create cluster list template src/ui/templates/kg/clusters.html
- [x] T011 [US3] Create cluster detail template src/ui/templates/kg/cluster.html

**Checkpoint**: Cluster browsing functional

## Phase 5: User Story 4 - Find Research Gaps (P2)

**Goal**: Researchers can search for research gaps by topic
**Independent Test**: Navigate to /ui/kg/gaps, enter a topic, verify categorized results

- [x] T012 [US4] Add kg_gaps route handler (GET /ui/kg/gaps) to src/ui/routes.py
- [x] T013 [US4] Create gap finder template src/ui/templates/kg/gaps.html

**Checkpoint**: Gap finder functional

## Phase 6: User Story 5 - Dashboard & Paper Integration (P3)

**Goal**: Dashboard shows KG stats; paper detail shows extracted KG nodes
**Independent Test**: Check dashboard for KG stats, check paper detail for KG nodes section

- [x] T014 [US5] Add KG stats to dashboard route handler in src/ui/routes.py
- [x] T015 [US5] Update src/ui/templates/partials/dashboard_stats.html with KG stats cards
- [x] T016 [US5] Add KG nodes section to src/ui/templates/kb/paper.html
- [x] T017 [US5] Update paper detail route to fetch KG nodes in src/ui/routes.py

## Phase 7: Polish & Verification

- [x] T018 Syntax check all modified Python files
- [x] T019 Start server and verify all 5 KG pages load without errors
