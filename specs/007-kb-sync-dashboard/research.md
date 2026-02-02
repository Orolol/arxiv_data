# Research: Knowledge Base Sync Dashboard

## Decision 1: Heatmap Data Aggregation Strategy

**Decision**: Server-side SQL aggregation returning pre-computed weekly counts.

**Rationale**: The heatmap needs papers grouped by ISO week/year. Doing this in SQL (`strftime('%W', published_date)`) is efficient and avoids sending all paper dates to the frontend. A single query returns ~52 rows per year — minimal data transfer.

**Alternatives considered**:
- Client-side aggregation (send all dates, group in JS): Too much data for large collections (100k+ papers)
- Materialized view / cache table: Over-engineering for SQLite; the query is fast enough with an index on `published_date`

## Decision 2: OAI-PMH Integration for arXiv Counts

**Decision**: Build a lightweight OAI-PMH harvester that fetches record counts per week from arXiv's OAI-PMH endpoint and caches them in a `arxiv_weekly_counts` table.

**Rationale**: ArXiv exposes OAI-PMH at `https://export.arxiv.org/oai2` with `ListRecords` and `ListIdentifiers` verbs. Using `ListIdentifiers` with `from`/`until` date parameters and the `arXiv` metadata prefix allows counting records without downloading full metadata. Results are paginated via resumption tokens. We store weekly counts locally and only re-fetch missing weeks.

**Alternatives considered**:
- arXiv API search with date filter: Rate-limited (3 req/s), no direct count endpoint, would need to paginate through all results
- Kaggle/external dataset: Stale, not self-updating
- Drop the feature: User explicitly wants coverage comparison

## Decision 3: Date Range Sync

**Decision**: Add `fetch_date_range(date_from, date_to)` method to `ArxivFetcher` that queries arXiv API with date-bounded search.

**Rationale**: The existing `fetch_recent(days)` only works relative to today. For heatmap click-to-sync, we need arbitrary date ranges. The arXiv API supports `submittedDate:[from TO to]` query syntax.

**Alternatives considered**:
- Reuse `fetch_recent` with computed days offset: Doesn't allow bounded end dates, fetches everything from start date to today
- OAI-PMH for actual paper fetching: Possible but OAI-PMH returns minimal metadata; arXiv API returns richer data needed for our pipeline

## Decision 4: Heatmap Component Approach

**Decision**: Custom SVG-based heatmap component using React + inline styles, no external charting library.

**Rationale**: GitHub's heatmap is a simple grid of colored rectangles. Building it as a custom SVG component gives full control over layout, tooltips, click handling (for sync), and styling with Tailwind/shadcn colors. Dependencies like D3 or chart libraries would be overkill.

**Alternatives considered**:
- cal-heatmap library: Additional dependency, limited customization for click-to-sync interaction
- recharts/nivo: Chart libraries designed for line/bar charts, heatmap support is an afterthought
- CSS Grid with divs: Works but SVG gives better control for precise cell sizing and hover behavior

## Decision 5: Pipeline Status Data Source

**Decision**: Use existing `/stats` endpoint response which already provides `by_extraction_status`, `by_embedding_status` breakdowns. Add `by_kg_status` to the same endpoint. No new endpoint needed for pipeline overview.

**Rationale**: The backend `get_stats()` already groups by extraction_status and embedding_status. Adding kg_status grouping is a one-line addition. The frontend just needs to reshape this data into a pipeline flow visualization.

**Alternatives considered**:
- New dedicated `/stats/pipeline` endpoint: Unnecessary duplication when `/stats` already has the data
- WebSocket push for live stats: Over-engineering; polling every 2-3s (already implemented) is sufficient

## Decision 6: Sync Progress Tracking

**Decision**: Reuse existing `/pipeline/{pipeline_id}/status` polling for sync progress. The pipeline service already tracks operation state with progress percentages.

**Rationale**: The `PipelineService` already maintains `OperationState` with `status`, `progress`, `total`, `processed`, `errors` per operation. The frontend just needs to poll this endpoint during active syncs.

**Alternatives considered**:
- WebSocket for real-time progress: A WS endpoint exists (`/ws/pipeline/{id}`) but it's simpler to poll status since the operation completes in minutes, not hours
- Custom sync tracking: Duplicates existing pipeline infrastructure

## Decision 7: Retry Failed Papers

**Decision**: Add a new endpoint `POST /pipeline/retry-failed` that re-queues papers with `failed` status at a specified stage back to `pending`, then triggers the pipeline for that stage.

**Rationale**: Currently there's no way to retry just failed papers. The pipeline always processes `pending` papers. Resetting failed papers to pending + running the pipeline stage achieves the retry behavior.

**Alternatives considered**:
- Dedicated retry queue: Over-engineering for single-user app
- Manual status reset via API: Works but less user-friendly than a single "retry" button
