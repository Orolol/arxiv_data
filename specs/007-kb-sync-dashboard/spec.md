# Feature Specification: Knowledge Base Sync Dashboard

**Feature Branch**: `007-kb-sync-dashboard`
**Created**: 2026-02-02
**Status**: Draft
**Input**: User description: "Visualiser ce que l'on a en base en terme de documents, frise à la GitHub montrant les papiers par semaine/année, total de papiers dispo sur arXiv, gestion facile de la synchronisation, dashboard fin et précis de l'état des datas dans le pipeline."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Pipeline Status Dashboard (Priority: P1)

A researcher opens the Knowledge Base page and immediately sees a detailed, precise breakdown of their data across the entire pipeline. They see at a glance how many papers have been downloaded, how many have been extracted (markdown), how many have been embedded into vectors, and how many have been inserted into the knowledge graph. Each stage shows counts for pending, processing, complete, and failed states. This gives them full visibility into where their data is and what still needs processing.

**Why this priority**: Without understanding the current state of the pipeline, users cannot make informed decisions about what to sync or process. This is the foundational view that all other features build upon.

**Independent Test**: Can be fully tested by navigating to the KB page and verifying pipeline stage counts match the actual database state.

**Acceptance Scenarios**:

1. **Given** a knowledge base with papers in various pipeline stages, **When** the user navigates to the KB page, **Then** they see a summary showing exact counts per stage (downloaded, extracted, embedded, KG-inserted) broken down by status (pending, complete, failed).
2. **Given** papers are currently being processed, **When** the dashboard is visible, **Then** the counts update automatically at regular intervals without requiring a manual refresh.
3. **Given** some papers have failed at a stage, **When** the user views the pipeline dashboard, **Then** failed counts are visually distinct (highlighted) and the user can understand which stage has issues.
4. **Given** an empty knowledge base, **When** the user views the dashboard, **Then** all counts show zero and a helpful message guides them to start syncing.

---

### User Story 2 - Paper Collection Heatmap (Priority: P2)

A researcher wants to understand the temporal coverage of their knowledge base. They see a GitHub-style contribution heatmap showing how many papers they have per week, organized by year. Each cell represents a week, with color intensity indicating the number of papers for that week. They can hover over a cell to see the exact count and date range. They can also see the total number of papers available on arXiv for those same periods, allowing them to understand their coverage gaps.

**Why this priority**: Visualizing temporal coverage is the key differentiating feature of this dashboard and directly addresses the user's need to understand what they have vs. what's available.

**Independent Test**: Can be fully tested by loading the heatmap view and verifying that weekly paper counts match database records grouped by published date.

**Acceptance Scenarios**:

1. **Given** papers with various published dates in the database, **When** the user views the heatmap, **Then** they see a grid with weeks as columns and years as rows, where cell color intensity reflects paper count for that week.
2. **Given** the user hovers over a heatmap cell, **When** the tooltip appears, **Then** it shows the exact paper count, the week's date range, and (if available) the estimated total papers on arXiv for that period.
3. **Given** certain weeks have no papers, **When** the heatmap renders, **Then** those cells appear in the lightest/empty color, making gaps immediately visible.
4. **Given** the database spans multiple years, **When** the user views the heatmap, **Then** they can see all years and easily scroll or navigate between them.

---

### User Story 3 - Sync Management (Priority: P3)

A researcher sees gaps in their heatmap or wants to expand their knowledge base. They can easily trigger synchronization actions: fetch recent papers (catch up to today), fetch papers from a specific date range (fill gaps or go further back in time), or re-process failed papers. The interface shows sync progress and estimated scope before starting.

**Why this priority**: Sync management is the actionable outcome of understanding the data state. Users first need to see what they have (US1, US2), then act on it.

**Independent Test**: Can be fully tested by triggering a sync action and verifying papers are fetched and appear in the dashboard.

**Acceptance Scenarios**:

1. **Given** the user sees gaps in their heatmap, **When** they click on an empty or sparse week cell, **Then** the sync date range is pre-filled for that week and the user can confirm to start fetching papers.
2. **Given** a sync is in progress, **When** the user views the dashboard, **Then** they see a progress indicator showing how many papers have been fetched so far.
3. **Given** papers have failed processing at some pipeline stage, **When** the user clicks "retry failed", **Then** those papers are re-queued for the failed stage.
4. **Given** the user wants older papers, **When** they specify a date range in the past, **Then** the system fetches papers published in that range from arXiv.

---

### Edge Cases

- What happens when arXiv API is unreachable during a sync operation? The user sees a clear error message and can retry.
- What happens when the database has papers with missing or malformed published dates? Those papers still appear in pipeline stats but are excluded from the heatmap with a note.
- What happens when a sync is already running and the user tries to start another? The system either queues the new request or informs the user that a sync is already in progress.
- What happens when the heatmap has an extremely large date range (10+ years)? The view remains performant with pagination or lazy loading by year.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST display a pipeline status overview showing paper counts for each processing stage (extraction, embedding, KG insertion) broken down by status (pending, processing, complete, failed).
- **FR-002**: System MUST auto-refresh pipeline statistics at regular intervals while the dashboard is visible.
- **FR-003**: System MUST display a GitHub-style heatmap showing paper counts per week, organized by year rows.
- **FR-004**: Heatmap cells MUST use color intensity to represent paper volume, with a clear legend.
- **FR-005**: System MUST show tooltips on heatmap cells with exact paper count and week date range.
- **FR-006**: System MUST periodically fetch aggregate paper counts from arXiv's OAI-PMH bulk metadata feed and display them alongside the user's collection counts per week to show coverage percentage.
- **FR-007**: Users MUST be able to trigger a "catch up" sync to fetch papers from their last sync date to today.
- **FR-008**: Users MUST be able to specify a custom date range and fetch papers from arXiv for that range.
- **FR-009**: Users MUST be able to retry failed papers at any pipeline stage.
- **FR-010**: System MUST show sync operation progress while a sync is running.
- **FR-011**: System MUST prevent concurrent sync operations or queue them, with clear user feedback.
- **FR-012**: Papers with invalid or missing published dates MUST still appear in pipeline statistics but be excluded from the heatmap.

### Key Entities

- **Paper**: A research paper with a published date, and statuses for each pipeline stage (extraction, embedding, KG insertion). Core entity for both heatmap and pipeline views.
- **Pipeline Stage**: A processing step (extract, embed, kg_insert). Each has an independent status per paper.
- **Weekly Aggregation**: A computed view grouping papers by ISO week number and year for heatmap display.
- **Sync Operation**: A user-initiated action to fetch papers from arXiv for a given date range, with progress tracking.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Users can identify the exact state of their knowledge base pipeline within 5 seconds of opening the dashboard.
- **SC-002**: Users can visually identify temporal gaps in their paper collection within 10 seconds using the heatmap.
- **SC-003**: Users can initiate a sync operation to fill a specific gap in under 3 clicks.
- **SC-004**: Pipeline statistics reflect the actual database state with no more than 5 seconds of delay.
- **SC-005**: The heatmap renders smoothly for collections spanning up to 10 years of data.
- **SC-006**: Users can understand their collection coverage (papers owned vs. available) at a glance for any given time period.

## Clarifications

### Session 2026-02-02

- Q: Should the heatmap be scoped to a specific arXiv category or show all papers? → A: All papers, no category filter. The heatmap shows the entire collection.
- Q: Can the user click a heatmap cell to trigger sync for that week? → A: Yes, clicking a week cell pre-fills the sync date range for that week.
- Q: How should arXiv total paper counts be sourced for coverage comparison? → A: Use arXiv OAI-PMH bulk metadata feed to periodically fetch aggregate counts.

## Assumptions

- ArXiv total paper counts per week are sourced from the OAI-PMH bulk metadata feed, fetched periodically and stored locally for heatmap comparison.
- The existing backend `/stats` endpoint returns data grouped by `extraction_status`, `embedding_status`, and `kg_status` which can be used directly for the pipeline dashboard.
- Papers have a `published_date` field that is populated for the vast majority of records.
- The existing sync infrastructure supports fetching papers by date range.
