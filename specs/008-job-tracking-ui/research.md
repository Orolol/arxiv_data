# Research: Job Tracking & Management UI

## R1: Pause/Resume Mechanism for Pipeline Operations

**Decision**: Cooperative cancellation via `threading.Event` flag checked between items in batch loops.

**Rationale**: The current pipeline runs operations in `run_in_executor` (thread pool). Python threads cannot be killed externally. A `threading.Event` (or `asyncio.Event` bridged to the thread) checked after each item provides graceful pause/resume. The pipeline already iterates item-by-item in each operation handler (`_run_extract`, `_run_embed`, `_run_kg_extract`), so inserting a check between items is straightforward.

**Alternatives considered**:
- `asyncio.Task.cancel()`: Operations run in executor threads, not coroutines — cancellation wouldn't propagate.
- `multiprocessing.Process`: Would require serializing all state; overkill for single-user app.
- Signal-based: Fragile on Windows/WSL, not worth the complexity.

**Implementation sketch**:
```python
# In PipelineState dataclass
pause_event: threading.Event  # Set = running, Clear = paused
cancel_flag: bool = False

# In each operation loop
for item in batch:
    self.state.pause_event.wait()  # Blocks if paused
    if self.state.cancel_flag:
        break
    process(item)
```

## R2: Job Queue Architecture

**Decision**: In-memory queue managed by a singleton `JobQueueManager` class, with job metadata persisted to SQLite for history.

**Rationale**: Single-user app, no need for Redis/Celery. An in-memory `collections.deque` with a background asyncio task that pops and executes jobs sequentially is sufficient. Jobs are persisted to SQLite at creation and updated at state transitions for history/recovery.

**Alternatives considered**:
- Redis + Celery: Massive overkill for single-user, single-server.
- SQLite-only queue (poll DB): Adds latency and complexity; in-memory is simpler.
- asyncio.Queue: Could work but deque allows reordering (insert/remove at arbitrary positions).

## R3: Time Estimation Algorithm

**Decision**: Exponentially weighted moving average (EWMA) with α=0.3, computed server-side, sent to frontend.

**Rationale**: EWMA balances responsiveness to throughput changes with stability. α=0.3 weights recent items more heavily (good for varying complexity like PDF extraction) while avoiding erratic jumps. Server-side computation ensures consistency and avoids frontend drift.

**Formula**: `throughput_ewma = α * current_rate + (1 - α) * previous_ewma`
**ETA**: `remaining_items / throughput_ewma`

**Alternatives considered**:
- Simple average (total_time / total_items): Doesn't adapt to changing throughput.
- Sliding window (last N items): Requires storing timestamps per item; more memory.
- Frontend-only calculation: Would drift if polling misses updates.

## R4: Job History Persistence

**Decision**: Two new SQLite tables: `jobs` (one row per pipeline run) and `job_operations` (one row per operation within a job). Retain 30 days, prune on startup.

**Rationale**: Existing `activity_log` stores events but not structured job state. Dedicated tables enable efficient filtering, sorting, and per-operation detail queries. 30-day retention keeps the DB small.

**Alternatives considered**:
- Reuse `activity_log`: Schema too loose (freeform JSON details); would require complex parsing for filters.
- Single `jobs` table with JSON operations column: Harder to query per-operation stats.

## R5: Drag-and-Drop Library

**Decision**: `@dnd-kit/core` + `@dnd-kit/sortable` for queue reordering.

**Rationale**: @dnd-kit is the modern React DnD library — lightweight, accessible, works with React 19, supports keyboard DnD. Better maintained than react-beautiful-dnd (archived). Sortable preset handles the queue reorder use case directly.

**Alternatives considered**:
- react-beautiful-dnd: Archived, React 19 compatibility uncertain.
- Native HTML drag-and-drop: Poor accessibility, inconsistent mobile support.
- Manual pointer events: Too much work for a solved problem.

## R6: Animation Library

**Decision**: `framer-motion` for state transitions and progress bar animations.

**Rationale**: Already the de facto React animation library. `AnimatePresence` handles mount/unmount transitions (job appearing/disappearing). `motion.div` with `layout` prop handles reordering animations. Spring physics for progress bars give a polished feel.

**Alternatives considered**:
- CSS transitions only: Can't animate mount/unmount or layout changes.
- react-spring: Good but less ecosystem support, fewer examples.
- GSAP: Overkill, imperative API doesn't fit React patterns.

## R7: Stall Detection

**Decision**: Server-side timer per operation. If no progress update for 60 seconds (configurable), mark operation as "stalled". Frontend shows warning.

**Rationale**: Server is the source of truth for operation state. A simple `last_progress_time` field on `OperationState`, checked on each status poll, is sufficient. The frontend just renders the stalled flag.

## R8: Connection Status

**Decision**: Frontend-only. TanStack Query's `onlineManager` + query error state. Show banner when queries fail consecutively (3+ failures).

**Rationale**: No backend work needed. TanStack Query already tracks online/offline and retries. A simple error counter on the polling queries triggers a connection warning banner. Auto-clears when queries succeed again.
