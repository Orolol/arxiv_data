# Data Model: Job Tracking & Management UI

## Entities

### Job

Represents a single pipeline execution instance.

| Field          | Type     | Description                                                    |
|----------------|----------|----------------------------------------------------------------|
| id             | string   | UUID, primary key                                              |
| name           | string   | Human-readable label (e.g., "Extract 500 papers")              |
| status         | enum     | queued, running, paused, completed, failed, cancelled, stalled |
| operations     | list     | Ordered list of Operation entities                             |
| created_at     | datetime | When the job was created / queued                              |
| started_at     | datetime | When execution began (null if still queued)                    |
| completed_at   | datetime | When execution finished (null if not done)                     |
| error          | string   | Top-level error message (null if no error)                     |
| queue_position | integer  | Position in queue (null if not queued)                         |
| config         | object   | Job parameters: operations list, batch size, date range, etc.  |

**State transitions**:
```
queued → running → completed
queued → running → paused → running → completed
queued → running → failed
queued → running → paused → cancelled
queued → running → cancelled
queued → cancelled
running → stalled → running → completed  (auto-recovers if progress resumes)
running → stalled → cancelled
```

**Uniqueness**: `id` is globally unique (UUID).

### Operation

Represents a single stage within a job.

| Field             | Type     | Description                                        |
|-------------------|----------|----------------------------------------------------|
| id                | integer  | Auto-increment, primary key                        |
| job_id            | string   | Foreign key to Job                                 |
| name              | string   | Operation type: sync, extract, embed, kg_extract   |
| status            | enum     | pending, running, completed, failed, stalled       |
| progress          | integer  | Percentage 0-100                                   |
| total             | integer  | Total items to process                             |
| processed         | integer  | Items completed so far                             |
| errors            | integer  | Count of failed items                              |
| error_message     | string   | First/most recent error (null if none)             |
| throughput        | float    | Current EWMA items/second (null before calibration)|
| eta_seconds       | float    | Estimated seconds remaining (null before calibration)|
| started_at        | datetime | When this operation began                          |
| completed_at      | datetime | When this operation finished                       |
| last_progress_at  | datetime | Last time progress was updated (for stall detection)|

**Relationships**: Many Operations belong to one Job. Ordered by execution sequence.

### JobQueue (in-memory only)

| Field    | Type        | Description                           |
|----------|-------------|---------------------------------------|
| items    | list[Job]   | Ordered list of queued jobs           |
| current  | Job or null | Currently executing job               |

Not persisted. Reconstructed on startup from `jobs` table (status=queued, ordered by queue_position).

## SQLite Schema

### Table: `jobs`

```sql
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    started_at TEXT,
    completed_at TEXT,
    error TEXT,
    queue_position INTEGER,
    config TEXT NOT NULL DEFAULT '{}'  -- JSON
);

CREATE INDEX idx_jobs_status ON jobs(status);
CREATE INDEX idx_jobs_created ON jobs(created_at DESC);
```

### Table: `job_operations`

```sql
CREATE TABLE IF NOT EXISTS job_operations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    progress INTEGER NOT NULL DEFAULT 0,
    total INTEGER NOT NULL DEFAULT 0,
    processed INTEGER NOT NULL DEFAULT 0,
    errors INTEGER NOT NULL DEFAULT 0,
    error_message TEXT,
    throughput REAL,
    eta_seconds REAL,
    started_at TEXT,
    completed_at TEXT,
    last_progress_at TEXT
);

CREATE INDEX idx_job_ops_job ON job_operations(job_id);
```

## Validation Rules

- `Job.status` must be one of: queued, running, paused, completed, failed, cancelled, stalled
- `Operation.status` must be one of: pending, running, completed, failed, stalled
- `Operation.progress` must be 0-100
- `Operation.processed` must be ≤ `Operation.total`
- `Job.config` must be valid JSON containing at minimum `operations: string[]`
- State transitions must follow the diagram above (no backwards transitions except stalled → running)

## Data Volume

- ~5-50 jobs per day typical usage
- ~1-5 operations per job
- 30-day retention = ~1500 job rows max, ~5000 operation rows max
- Pruning: DELETE FROM jobs WHERE completed_at < datetime('now', '-30 days') AND status IN ('completed', 'failed', 'cancelled')
