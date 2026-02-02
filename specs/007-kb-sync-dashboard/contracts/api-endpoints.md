# API Contracts: Knowledge Base Sync Dashboard

## Existing Endpoints (modified)

### GET /stats
**Change**: Add `by_kg_status` field to response.

```json
{
  "total_papers": 1234,
  "by_extraction_status": { "pending": 100, "completed": 1000, "failed": 34 },
  "by_embedding_status": { "pending": 200, "completed": 900, "failed": 34 },
  "by_kg_status": { "pending": 500, "completed": 700, "failed": 34 },
  "by_category": { "cs.AI": 500, "cs.CL": 300 },
  "total_chunks": 5000,
  "total_enriched_chunks": 3000,
  "...": "existing fields unchanged"
}
```

## New Endpoints

### GET /stats/heatmap
Returns weekly paper counts for the heatmap, optionally with arXiv comparison data.

**Query Parameters**:
- `year_from` (int, optional): Start year. Default: earliest paper year.
- `year_to` (int, optional): End year. Default: current year.

**Response** (200):
```json
{
  "weeks": [
    {
      "year": 2024,
      "week": 1,
      "local_count": 15,
      "arxiv_count": 3200,
      "week_start": "2024-01-01",
      "week_end": "2024-01-07"
    },
    {
      "year": 2024,
      "week": 2,
      "local_count": 0,
      "arxiv_count": 3100,
      "week_start": "2024-01-08",
      "week_end": "2024-01-14"
    }
  ],
  "year_range": [2023, 2024, 2025],
  "max_local_count": 42,
  "max_arxiv_count": 5000
}
```

### POST /sync/date-range
Trigger paper sync for a specific date range.

**Request Body**:
```json
{
  "date_from": "2024-01-01",
  "date_to": "2024-01-07"
}
```

**Response** (200):
```json
{
  "pipeline_id": "uuid-string",
  "status": "started",
  "ws_url": "/ws/pipeline/{pipeline_id}"
}
```

### POST /sync/catch-up
Trigger sync from last sync date to today.

**Response** (200):
```json
{
  "pipeline_id": "uuid-string",
  "status": "started",
  "ws_url": "/ws/pipeline/{pipeline_id}"
}
```

### POST /pipeline/retry-failed
Reset failed papers at a stage back to pending, then run that pipeline stage.

**Request Body**:
```json
{
  "stage": "extraction" | "embedding" | "kg_extraction"
}
```

**Response** (200):
```json
{
  "pipeline_id": "uuid-string",
  "reset_count": 12,
  "status": "started"
}
```

### POST /arxiv/refresh-counts
Trigger OAI-PMH fetch to update arXiv weekly paper counts.

**Query Parameters**:
- `year_from` (int, optional): Start year. Default: 2020.
- `year_to` (int, optional): End year. Default: current year.

**Response** (200):
```json
{
  "status": "started",
  "weeks_to_fetch": 260
}
```

### GET /arxiv/counts-status
Check status of the OAI-PMH count cache.

**Response** (200):
```json
{
  "total_weeks_cached": 200,
  "oldest_week": "2020-W01",
  "newest_week": "2025-W52",
  "last_refresh": "2026-02-01T10:00:00Z"
}
```
