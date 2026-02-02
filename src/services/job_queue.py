"""Job queue manager — singleton that runs jobs sequentially."""
import asyncio
import threading
import uuid
import structlog
from collections import deque
from datetime import datetime
from typing import Optional

from src.storage.database import Database
from src.services.pipeline_service import PipelineService

logger = structlog.get_logger(__name__)


class JobQueueManager:
    """Manages a sequential job queue with pause/resume/cancel support."""

    _instance: Optional["JobQueueManager"] = None
    _lock = threading.Lock()

    def __new__(cls, *args, **kwargs):
        with cls._lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance._initialized = False
            return cls._instance

    def __init__(self, db: Database):
        if self._initialized:
            return
        self.db = db
        self._queue: deque[str] = deque()  # job IDs
        self._current_job_id: Optional[str] = None
        self._current_pipeline: Optional[PipelineService] = None
        self._pause_event = threading.Event()
        self._pause_event.set()  # Start in running state
        self._cancel_flag = False
        self._processing = False
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._initialized = True

        # Recover from restart
        self._recover_on_startup()

    def _recover_on_startup(self):
        """Mark interrupted jobs and reconstruct queue."""
        with self.db._get_connection() as conn:
            # Mark running/paused jobs as failed (server restarted)
            conn.execute(
                "UPDATE jobs SET status = 'failed', error = 'Server restarted', completed_at = datetime('now') "
                "WHERE status IN ('running', 'paused', 'stalled')"
            )
            # Reconstruct queue from queued jobs
            rows = conn.execute(
                "SELECT id FROM jobs WHERE status = 'queued' ORDER BY queue_position"
            ).fetchall()
            self._queue = deque(row["id"] for row in rows)

        if self._queue:
            logger.info("job_queue_recovered", queued_count=len(self._queue))

    def enqueue(self, job_id: str) -> dict:
        """Add a job to the queue and start processing if idle."""
        self._queue.append(job_id)
        logger.info("job_enqueued", job_id=job_id, queue_size=len(self._queue))

        # Start processing loop if not already running
        if not self._processing:
            self._start_processing()

        return self.db.get_job(job_id)

    def _start_processing(self):
        """Start the background processing loop."""
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                loop.create_task(self._process_loop())
            else:
                asyncio.ensure_future(self._process_loop())
        except RuntimeError:
            pass

    async def _process_loop(self):
        """Process jobs sequentially from the queue."""
        if self._processing:
            return
        self._processing = True

        try:
            while self._queue:
                job_id = self._queue.popleft()
                self._current_job_id = job_id
                self._cancel_flag = False
                self._pause_event.set()

                job = self.db.get_job(job_id)
                if not job or job["status"] != "queued":
                    continue

                logger.info("job_starting", job_id=job_id)
                self.db.update_job_status(job_id, "running", started_at=datetime.now().isoformat())

                try:
                    pipeline = PipelineService(self.db)
                    pipeline.pause_event = self._pause_event
                    pipeline._cancel_flag = False
                    self._current_pipeline = pipeline

                    config = job.get("config", {})
                    operations = config.get("operations", [op["name"] for op in job["operations"]])
                    batch_size = config.get("batch_size", 500)

                    # Update operation IDs mapping
                    db_ops = job["operations"]

                    def progress_callback(pipeline_id: str, state_dict: dict):
                        """Sync pipeline state back to DB."""
                        for i, op_state in enumerate(state_dict.get("operations", [])):
                            if i < len(db_ops):
                                self.db.update_operation(
                                    db_ops[i]["id"],
                                    status=op_state["status"],
                                    progress=op_state["progress"],
                                    total=op_state["total"],
                                    processed=op_state["processed"],
                                    errors=op_state["errors"],
                                    error_message=op_state.get("error_message"),
                                    throughput=op_state.get("throughput"),
                                    eta_seconds=op_state.get("eta_seconds"),
                                    last_progress_at=datetime.now().isoformat(),
                                )

                    # Propagate cancel flag
                    def _check_cancel():
                        return self._cancel_flag

                    pipeline._cancel_flag_fn = _check_cancel

                    # Run in executor
                    loop = asyncio.get_event_loop()
                    result = await loop.run_in_executor(
                        None,
                        pipeline.run,
                        operations,
                        config.get("sync_days", 7),
                        batch_size,
                        batch_size,
                        progress_callback,
                    )

                    # Check if cancelled
                    if self._cancel_flag:
                        final_status = "cancelled"
                    else:
                        final_status = result.get("status", "completed")

                    self.db.update_job_status(
                        job_id,
                        final_status,
                        error=result.get("error"),
                        completed_at=datetime.now().isoformat(),
                    )

                    # Final sync of operations
                    for i, op_state in enumerate(result.get("operations", [])):
                        if i < len(db_ops):
                            completed_at_val = None
                            if op_state["status"] in ("completed", "failed"):
                                completed_at_val = op_state.get("completed_at") or datetime.now().isoformat()
                            self.db.update_operation(
                                db_ops[i]["id"],
                                status=op_state["status"],
                                progress=op_state["progress"],
                                total=op_state["total"],
                                processed=op_state["processed"],
                                errors=op_state["errors"],
                                error_message=op_state.get("error_message"),
                                completed_at=completed_at_val,
                            )

                    logger.info("job_completed", job_id=job_id, status=final_status)

                except Exception as e:
                    logger.error("job_failed", job_id=job_id, error=str(e))
                    self.db.update_job_status(
                        job_id, "failed", error=str(e), completed_at=datetime.now().isoformat()
                    )
                finally:
                    self._current_job_id = None
                    self._current_pipeline = None

        finally:
            self._processing = False

    def pause_job(self, job_id: str) -> dict | None:
        """Pause the currently running job."""
        if self._current_job_id != job_id:
            return None
        self._pause_event.clear()
        self.db.update_job_status(job_id, "paused")
        logger.info("job_paused", job_id=job_id)
        return self.db.get_job(job_id)

    def resume_job(self, job_id: str) -> dict | None:
        """Resume a paused job."""
        job = self.db.get_job(job_id)
        if not job or job["status"] != "paused":
            return None
        self._pause_event.set()
        self.db.update_job_status(job_id, "running")
        logger.info("job_resumed", job_id=job_id)
        return self.db.get_job(job_id)

    def cancel_job(self, job_id: str) -> dict | None:
        """Cancel a running, paused, or queued job."""
        job = self.db.get_job(job_id)
        if not job:
            return None

        if job["status"] == "queued":
            # Remove from queue
            try:
                self._queue.remove(job_id)
            except ValueError:
                pass
            self.db.update_job_status(job_id, "cancelled", completed_at=datetime.now().isoformat())
        elif job["status"] in ("running", "paused", "stalled"):
            self._cancel_flag = True
            self._pause_event.set()  # Unblock if paused
            # Status will be set to 'cancelled' in the process loop
        else:
            return None

        logger.info("job_cancelled", job_id=job_id)
        return self.db.get_job(job_id)

    def reorder_queue(self, job_ids: list[str]):
        """Reorder queued jobs."""
        # Validate all are queued
        queued_ids = set(self._queue)
        if set(job_ids) != queued_ids:
            raise ValueError("job_ids must contain exactly all queued job IDs")
        self._queue = deque(job_ids)
        # Update positions in DB
        with self.db._get_connection() as conn:
            for i, jid in enumerate(job_ids):
                conn.execute("UPDATE jobs SET queue_position = ? WHERE id = ?", (i + 1, jid))
        logger.info("queue_reordered", order=job_ids)

    def list_queue(self) -> list[str]:
        """Return ordered list of queued job IDs."""
        return list(self._queue)

    @property
    def current_job_id(self) -> str | None:
        return self._current_job_id
