# Data Model: Knowledge Base Sync Dashboard

## Existing Entities (modified)

### Paper (existing table `papers`)
No schema changes. Relevant fields for this feature:
- `id` (TEXT PK): arXiv ID
- `published_date` (TEXT): ISO date, used for heatmap grouping
- `extraction_status` (TEXT): pending | processing | completed | failed
- `embedding_status` (TEXT): pending | processing | completed | failed
- `kg_status` (TEXT): pending | processing | completed | failed

### Stats Response (existing, enhanced)
Add `by_kg_status` grouping to `get_stats()`:
```
by_kg_status: { "pending": int, "completed": int, "failed": int }
```

## New Entities

### ArxivWeeklyCount (new table `arxiv_weekly_counts`)
Caches total arXiv paper counts per ISO week, fetched via OAI-PMH.

| Field        | Type    | Description                              |
|-------------|---------|------------------------------------------|
| year        | INTEGER | ISO year (e.g., 2024)                    |
| week        | INTEGER | ISO week number (1-53)                   |
| count       | INTEGER | Total papers published on arXiv that week |
| fetched_at  | TEXT    | ISO timestamp of when this was last fetched |

**Primary Key**: (year, week)

### WeeklyAggregation (computed, not stored)
Returned by the heatmap endpoint. Combines local paper counts with arXiv totals.

| Field        | Type    | Description                                |
|-------------|---------|---------------------------------------------|
| year        | int     | ISO year                                     |
| week        | int     | ISO week number                              |
| local_count | int     | Papers in our database for this week         |
| arxiv_count | int?    | Total arXiv papers (null if not yet fetched) |
| week_start  | string  | Monday of that ISO week (YYYY-MM-DD)         |
| week_end    | string  | Sunday of that ISO week (YYYY-MM-DD)         |

### SyncOperation (transient, in-memory via PipelineService)
Reuses existing `PipelineState` with `OperationState` per operation. No new persistence needed.

## Relationships

```
Paper --[grouped by published_date]--> WeeklyAggregation
ArxivWeeklyCount --[joined by year+week]--> WeeklyAggregation
SyncOperation --[triggers]--> ArxivFetcher --[creates]--> Paper
```

## State Transitions

### Paper Pipeline Status (per stage)
```
pending --> processing --> completed
                      \--> failed --> pending (via retry)
```

### Sync Operation
```
idle --> running --> completed
               \--> failed
```
