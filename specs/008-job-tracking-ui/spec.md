# Feature Specification: Job Tracking & Management UI

**Feature Branch**: `008-job-tracking-ui`
**Created**: 2026-02-02
**Status**: Draft
**Input**: User description: "We need a better job tracking / management UI. We need to be able to pause, get time estimation, etc. This needs lot of attention and polish. This part is essential to the app, and can be really CPU intensive, so the user needs to know where their resources are going. Please make it nice, polished."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Real-Time Job Dashboard (Priority: P1)

A user launches a pipeline (sync, extract, embed, or KG extraction) and needs to see exactly what is happening in real time. The dashboard shows all active jobs with live progress bars, current operation, items processed vs total, elapsed time, and estimated time remaining. Each job card is visually distinct and updates smoothly without flickering.

**Why this priority**: Without real-time visibility, the user has no idea what their system is doing. This is the foundation of the entire feature — every other story builds on it.

**Independent Test**: Can be tested by starting any pipeline operation and observing that the dashboard shows live progress with all metrics updating in real time.

**Acceptance Scenarios**:

1. **Given** a pipeline is running, **When** the user views the dashboard, **Then** they see a job card with: job name, status badge, progress bar (animated), items processed / total, elapsed time, and estimated time remaining.
2. **Given** multiple pipelines are running simultaneously, **When** the user views the dashboard, **Then** all active jobs are listed with individual progress indicators, sorted by most recently started.
3. **Given** a job completes, **When** the dashboard updates, **Then** the job card transitions smoothly to a "completed" state showing total duration, items processed, and a success indicator.
4. **Given** a job fails, **When** the dashboard updates, **Then** the job card shows an error state with the error message, the operation that failed, and how many items were processed before failure.

---

### User Story 2 - Pause, Resume & Cancel Jobs (Priority: P1)

A user realizes they need to pause a running pipeline — perhaps to free up CPU for another task, or to investigate an issue. They can pause any running job, which gracefully stops processing after the current item completes. They can later resume from where it left off, or cancel it entirely.

**Why this priority**: CPU-intensive operations block the system. Users must have control to manage resources. This directly addresses the core need of resource management.

**Independent Test**: Can be tested by starting a pipeline, pausing it, verifying processing stops, resuming it, and confirming it continues from the correct position.

**Acceptance Scenarios**:

1. **Given** a pipeline is running, **When** the user clicks "Pause", **Then** the system finishes processing the current item and stops, showing a "paused" status with progress preserved.
2. **Given** a pipeline is paused, **When** the user clicks "Resume", **Then** processing continues from the next unprocessed item.
3. **Given** a pipeline is running or paused, **When** the user clicks "Cancel", **Then** a confirmation dialog appears. On confirm, the job is stopped and marked as cancelled. Items already processed are preserved.
4. **Given** a pipeline is paused, **When** the user views the dashboard, **Then** the job card clearly indicates paused state with a distinct visual treatment (e.g., muted colors, pause icon).

---

### User Story 3 - Time Estimation & Resource Metrics (Priority: P1)

A user wants to know how long their pipeline will take and how much throughput it's achieving. The dashboard shows estimated time remaining (based on rolling average throughput) and throughput metrics (items/second).

**Why this priority**: Resource-intensive operations need transparency. Users should plan around estimated completion times and understand processing speed to make informed decisions about running additional tasks.

**Independent Test**: Can be tested by running a pipeline with at least 50 items and verifying that time estimates appear after initial calibration and become increasingly accurate.

**Acceptance Scenarios**:

1. **Given** a pipeline has processed at least 10 items, **When** the user views the job card, **Then** an estimated time remaining is displayed based on current throughput.
2. **Given** a pipeline is running, **When** the user views the job card, **Then** throughput is displayed as items processed per second (rolling 30-second average).
3. **Given** a pipeline has just started (fewer than 10 items processed), **When** the user views the job card, **Then** the time estimate shows "Calculating..." instead of an inaccurate guess.
4. **Given** a pipeline's throughput changes significantly (e.g., due to varying item complexity), **When** the estimate updates, **Then** it adapts smoothly using a weighted moving average rather than jumping erratically.

---

### User Story 4 - Polished Visual Design & Animations (Priority: P1)

The entire job management interface should feel premium and intentional. Smooth animations for progress updates, clear visual hierarchy, consistent iconography, and a dark-mode-first design that uses color purposefully for each job state.

**Why this priority**: The user explicitly requested polish. A polished UI builds confidence that the system is reliable and well-built, which is critical for a resource-intensive tool.

**Independent Test**: Can be tested by visual inspection: animations are smooth (no jank), colors are consistent and meaningful, states are clearly distinguishable, and the layout is clean with generous whitespace.

**Acceptance Scenarios**:

1. **Given** a job transitions between states (queued → running → paused → completed), **When** the UI updates, **Then** the transition is animated smoothly (no abrupt jumps or flickers).
2. **Given** the dashboard is viewed on different screen sizes, **When** the layout adjusts, **Then** all information remains readable and the layout doesn't break (responsive down to 768px width).
3. **Given** any job state, **When** the user views the dashboard, **Then** the state is immediately recognizable through consistent use of color, icons, and typography without needing to read status text.

---

### User Story 5 - Job History (Priority: P2)

A user wants to review past pipeline runs to understand patterns — which operations failed, how long things typically take, and whether performance is improving or degrading. A history view shows completed and failed jobs with summaries.

**Why this priority**: While real-time tracking is essential, historical context helps users optimize their workflow and diagnose recurring issues.

**Independent Test**: Can be tested by running several pipelines to completion/failure and verifying the history view shows accurate summaries with filtering and sorting.

**Acceptance Scenarios**:

1. **Given** multiple pipelines have been run, **When** the user views the history, **Then** they see a list of past jobs with: name, status, duration, items processed, error count, and completion timestamp.
2. **Given** a completed job in history, **When** the user expands it, **Then** they see per-operation details: duration, items processed, errors, and throughput.
3. **Given** the history contains many entries, **When** the user applies filters (by status, operation type, or date range), **Then** the list updates to show only matching jobs.

---

### User Story 6 - Job Queue & Prioritization (Priority: P2)

A user wants to queue multiple pipeline operations and control their execution order. They can reorder queued jobs, and the system processes them sequentially to avoid CPU overload.

**Why this priority**: Managing multiple operations is important for power users, but the core value is delivered by P1 stories. Queue management enhances the workflow.

**Independent Test**: Can be tested by queuing multiple operations and verifying they execute in the specified order, with the ability to reorder before execution begins.

**Acceptance Scenarios**:

1. **Given** a job is already running, **When** the user starts another pipeline operation, **Then** the new job is added to a visible queue with a "queued" status instead of starting immediately.
2. **Given** multiple jobs are queued, **When** the user drags a job to a different position, **Then** the execution order updates accordingly.
3. **Given** a queued job, **When** the user clicks "Cancel" on it, **Then** it is removed from the queue without affecting running or other queued jobs.
4. **Given** the running job completes, **When** the queue is not empty, **Then** the next job in queue starts automatically.

---

### Edge Cases

- What happens when the server restarts while a job is running? The job should appear as "interrupted" in the dashboard with the option to retry from where it left off.
- What happens when a job is paused for an extended period (hours/days)? The paused state persists and the job can still be resumed. The dashboard shows how long it has been paused.
- What happens when all items in a batch fail? The job enters a "failed" state with a clear summary of errors and a "Retry Failed" action.
- What happens when the user navigates away from the dashboard and returns? The dashboard state is fully reconstructed from the backend — no progress is lost.
- What happens when the backend is unreachable? The dashboard shows a connection error indicator and retries automatically, resuming updates when connectivity is restored.
- What happens when throughput is zero (e.g., processing is stuck)? After a configurable timeout, the dashboard flags the job as "stalled" with a warning.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST display all active, queued, paused, and recently completed jobs in a unified dashboard view that replaces the existing sync-panel within the Knowledge Base dashboard.
- **FR-002**: System MUST show real-time progress for each job including: progress bar, items processed / total, elapsed time, and estimated time remaining.
- **FR-003**: System MUST allow users to pause a running job, which gracefully stops after the current item completes.
- **FR-004**: System MUST allow users to resume a paused job from the exact point where it was paused.
- **FR-005**: System MUST allow users to cancel a running or paused job with a confirmation dialog.
- **FR-006**: System MUST calculate and display estimated time remaining based on a weighted moving average of throughput.
- **FR-007**: System MUST display throughput as items per second using a 30-second rolling average.
- **FR-008**: System MUST queue new jobs when a pipeline is already running, processing them sequentially.
- **FR-009**: System MUST allow users to reorder queued jobs via drag-and-drop.
- **FR-010**: System MUST persist job history including: status, duration, items processed, errors, and per-operation details.
- **FR-011**: System MUST allow users to filter and sort job history by status, operation type, and date range.
- **FR-012**: System MUST display job state transitions with smooth animations (no abrupt UI changes).
- **FR-013**: System MUST detect stalled jobs (zero throughput for a configurable duration) and flag them with a warning.
- **FR-014**: System MUST show a connection status indicator and auto-retry when the backend is unreachable.
- **FR-015**: System MUST use consistent, meaningful color coding for all job states: running (blue), paused (amber), completed (green), failed (red), queued (muted/grey), stalled (orange warning).
- **FR-016**: System MUST preserve all progress when a job is paused or cancelled — already-processed items are never reprocessed.
- **FR-017**: System MUST display per-operation breakdown within each job (e.g., sync, extract, embed, KG stages).

### Key Entities

- **Job**: A pipeline execution instance. Has an ID, status (queued, running, paused, completed, failed, cancelled, stalled), list of operations, creation timestamp, start timestamp, completion timestamp, and error information.
- **Operation**: A single stage within a job (sync, extract, embed, kg_extract). Has a name, status, progress (0-100), total items, processed items, error count, throughput, and estimated time remaining.
- **Job Queue**: An ordered list of pending jobs awaiting execution. Supports reordering.
- **Job History**: A persistent record of all completed, failed, and cancelled jobs with their full execution details.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Users can identify the current state of any job within 2 seconds of viewing the dashboard (clear visual hierarchy and color coding).
- **SC-002**: Time estimates are within 20% accuracy after 10% of a job's items have been processed.
- **SC-003**: Pausing a job stops processing within 5 seconds (after current item completes).
- **SC-004**: The dashboard updates smoothly with no visible jank or flickering during progress updates.
- **SC-005**: All job transitions (start, pause, resume, complete, fail) are reflected in the UI within 2 seconds.
- **SC-006**: Job history retains records for at least 30 days, accessible with filtering in under 1 second.
- **SC-007**: The dashboard is fully functional and visually consistent on screens 768px wide and above.
- **SC-008**: Users can pause and resume a job without any data loss — processing continues exactly from where it stopped.

## Clarifications

### Session 2026-02-02

- Q: Where does the job tracker live relative to the existing KB dashboard? → A: Replaces the existing sync-panel component inside the KB dashboard, becoming the primary pipeline control center in-place.

## Assumptions

- The backend can be extended to support pause/resume/cancel signals for pipeline operations (currently runs to completion).
- Job queue management is handled server-side to ensure consistency across multiple clients.
- Time estimates use a weighted moving average to balance responsiveness with stability.
- Job history is stored in the existing SQLite database in a new or extended table.
- The existing polling-based approach (2-3 second intervals) is acceptable for real-time updates; WebSocket upgrade is not required but could be a future enhancement.
- Sequential job execution is preferred to avoid CPU overload — parallel execution is out of scope.
