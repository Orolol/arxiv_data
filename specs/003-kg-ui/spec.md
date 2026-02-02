# Feature Specification: Knowledge Graph UI

**Feature Branch**: `003-kg-ui`
**Created**: 2026-02-01
**Status**: Draft
**Input**: User description: "Add Knowledge Graph UI pages to the web interface: node browsing/search, node detail with relationships, cluster listing and detail with summaries, research gap finder, KG stats on dashboard, and KG nodes on paper detail pages"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Browse and Search Knowledge Graph Nodes (Priority: P1)

A researcher opens the Knowledge Graph section and sees a list of extracted knowledge nodes (methods, concepts, results, limitations, datasets, future directions). They can filter by node type and search by keyword to find specific research concepts. Each node shows its name, type, description excerpt, and how many papers contributed to it.

**Why this priority**: This is the primary entry point to the KG — without node browsing, no other KG UI feature is useful.

**Independent Test**: Navigate to the KG nodes page, verify nodes are listed, use the search box to find a concept, filter by node type, and confirm results update.

**Acceptance Scenarios**:

1. **Given** the KG contains nodes, **When** a user navigates to the KG nodes page, **Then** they see a paginated list of nodes with name, type badge, description excerpt, and source paper count.
2. **Given** the user is on the KG nodes page, **When** they type a search query, **Then** the list filters to show only semantically matching nodes.
3. **Given** the user is on the KG nodes page, **When** they select a node type filter (e.g., "method"), **Then** only nodes of that type are displayed.
4. **Given** the KG contains no nodes, **When** a user navigates to the KG nodes page, **Then** they see an empty state message explaining that KG extraction has not been run yet.

---

### User Story 2 - View Node Detail with Relationships (Priority: P1)

A researcher clicks on a node to see its full detail: complete description, aliases, source papers, and all relationships (edges) connecting it to other nodes. The relationships are grouped by type (IMPROVES, EXTENDS, CONTRADICTS, etc.) and each shows the connected node with a confidence score. The researcher can click any connected node to navigate to it.

**Why this priority**: Understanding relationships between concepts is the core value of a knowledge graph. Without this, nodes are just a flat list.

**Independent Test**: Click any node from the nodes list, verify the detail page shows the node's info, its edges grouped by relation type, and that clicking a neighbor navigates to that node's detail.

**Acceptance Scenarios**:

1. **Given** a node exists with edges, **When** the user navigates to the node detail page, **Then** they see the node's name, type, full description, aliases, and a list of source papers.
2. **Given** a node has outgoing and incoming edges, **When** viewing the detail page, **Then** edges are displayed in a table showing relation type, connected node name (as a link), confidence score, and source paper.
3. **Given** a node belongs to a cluster, **When** viewing the detail page, **Then** the cluster name is shown as a link to the cluster detail page.
4. **Given** a node ID that does not exist, **When** the user navigates to its detail URL, **Then** a "node not found" message is displayed.

---

### User Story 3 - Explore Research Clusters (Priority: P2)

A researcher browses research clusters to get an overview of the research landscape. The clusters page shows a list of clusters with their name, LLM-generated summary excerpt, node count, paper count, and number of key findings. Clicking a cluster shows the full detail: complete summary, key findings, open research questions, member nodes, and subclusters.

**Why this priority**: Clusters provide the high-level research landscape view. Important but secondary to individual node browsing.

**Independent Test**: Navigate to the clusters page, verify clusters are listed with summaries. Click a cluster, verify the detail page shows summary, key findings, open questions, and member nodes.

**Acceptance Scenarios**:

1. **Given** clusters exist, **When** the user navigates to the clusters page, **Then** they see a list of clusters with name, summary excerpt (first 200 characters), node count, and paper count.
2. **Given** the user clicks a cluster, **When** the cluster detail page loads, **Then** they see the full summary, a list of key findings, a list of open research questions, and a table of member nodes.
3. **Given** a cluster has subclusters, **When** viewing the cluster detail, **Then** subclusters are listed with links to their detail pages.
4. **Given** no clusters exist, **When** the user navigates to the clusters page, **Then** they see an empty state message.

---

### User Story 4 - Find Research Gaps (Priority: P2)

A researcher uses the gap finder to discover unexplored research opportunities. They enter a topic and the system returns detected gaps categorized by type: combination gaps (methods never combined), scaling gaps (results only at small scale), contradictions (unresolved conflicts), and stale directions (abandoned future work). Each gap shows a description and related nodes.

**Why this priority**: Gap detection is a unique feature that provides actionable research insights, but requires populated graph data first.

**Independent Test**: Navigate to the gaps page, enter a topic, verify gaps are returned with type, description, and related node links.

**Acceptance Scenarios**:

1. **Given** the user is on the gaps page, **When** they enter a topic and submit, **Then** detected gaps are displayed grouped by gap type.
2. **Given** gaps are found, **When** viewing the results, **Then** each gap shows its type (as a badge), description, evidence text, and links to related nodes.
3. **Given** no gaps are found for a topic, **When** viewing the results, **Then** a message indicates no gaps were detected for that topic.
4. **Given** the user has not entered a topic, **When** the page loads, **Then** the search form is shown with an explanation of what gap detection does.

---

### User Story 5 - KG Stats on Dashboard and Paper Detail (Priority: P3)

The main dashboard shows KG statistics (total nodes, edges, clusters, KG extraction progress) alongside existing stats. Additionally, when viewing a paper's detail page, if that paper has been processed through KG extraction, the user sees the knowledge nodes extracted from it with links to their detail pages.

**Why this priority**: Dashboard integration and paper-level KG info are polish features that improve discoverability but are not essential for KG browsing.

**Independent Test**: Check dashboard for KG stats card. Navigate to a KG-processed paper, verify extracted nodes are shown.

**Acceptance Scenarios**:

1. **Given** the KG contains data, **When** the user views the dashboard, **Then** they see KG stats: total nodes, total edges, total clusters, and a KG extraction progress bar.
2. **Given** a paper has kg_status="completed", **When** the user views that paper's detail page, **Then** a "Knowledge Graph" section shows the nodes extracted from this paper with type badges and links.
3. **Given** a paper has kg_status="pending", **When** the user views that paper's detail page, **Then** the KG section shows "KG extraction pending" status.

---

### Edge Cases

- What happens when the KG has thousands of nodes? Pagination is required with a reasonable page size (20-50 items).
- How does the UI handle nodes with very long descriptions? Descriptions are truncated with expand/collapse capability.
- What happens when a node has no edges? The edges section shows "No relationships found" message.
- What if a cluster has no summary yet (stale or never generated)? Show "Summary pending" placeholder.
- What happens when the gap detector returns no results? Show an informative "No gaps found" message with suggestion to try broader topics.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST provide a dedicated "Knowledge Graph" section in the main navigation.
- **FR-002**: System MUST display KG nodes in a searchable, filterable list with semantic search support.
- **FR-003**: System MUST show node detail pages with full metadata, aliases, source papers, and all relationships.
- **FR-004**: System MUST display edges grouped by relation type with confidence scores and source paper references.
- **FR-005**: System MUST provide navigation between connected nodes (clicking a neighbor opens its detail).
- **FR-006**: System MUST list clusters with summaries, node counts, and paper counts.
- **FR-007**: System MUST show cluster detail pages with full summary, key findings, open questions, member nodes, and subclusters.
- **FR-008**: System MUST provide a gap finder page where users enter a topic and receive categorized research gaps.
- **FR-009**: System MUST show KG statistics (nodes, edges, clusters, extraction progress) on the dashboard.
- **FR-010**: System MUST show KG-extracted nodes on paper detail pages for papers that have been processed.
- **FR-011**: System MUST handle empty states gracefully with informative messages when no data is available.
- **FR-012**: System MUST paginate long lists (nodes, cluster members) to maintain usable page load times.
- **FR-013**: System MUST use consistent visual indicators (badges) for node types and relation types.

### Key Entities

- **KG Node**: A knowledge concept extracted from papers — has a type (concept, method, result, limitation, future_direction, dataset, metric), name, description, aliases, and source papers.
- **KG Edge**: A directed relationship between two nodes — has a relation type (IMPROVES, EXTENDS, CONTRADICTS, USES, BUILDS_ON, etc.), confidence score, and source paper.
- **KG Cluster**: A group of semantically related nodes — has a name, LLM-generated summary, key findings, open questions, and member nodes.
- **Research Gap**: A detected unexplored opportunity — has a type (combination, scaling, contradiction, stale_direction), description, evidence, and related nodes.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Users can find any specific research concept in the knowledge graph within 10 seconds using search.
- **SC-002**: Users can navigate from any node to its related nodes in a single click.
- **SC-003**: Users can view the full research landscape (clusters with summaries) on a single page.
- **SC-004**: Users can discover research gaps for any topic within 15 seconds of entering a query.
- **SC-005**: Dashboard displays KG extraction progress alongside existing pipeline stats.
- **SC-006**: All KG pages load within 2 seconds for graphs with up to 100,000 nodes.
- **SC-007**: Paper detail pages show extracted knowledge nodes when KG processing is complete.

## Assumptions

- The existing KG backend API endpoints are fully functional and return correct data.
- The existing UI design system (cards, badges, tables, HTMX patterns) will be reused for consistency.
- Node search uses the existing semantic search infrastructure (embeddings + vector store).
- Gap detection may return empty results for topics with insufficient graph data — this is expected behavior, not an error.
- The KG UI does not provide write operations (no triggering KG builds from UI) — that remains in the Pipeline section.
