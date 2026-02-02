import time
import threading
import uuid
import structlog
from typing import Optional, Callable
from datetime import datetime
from dataclasses import dataclass, field, asdict

from src.storage.database import Database

logger = structlog.get_logger(__name__)


@dataclass
class OperationState:
    """State for a single operation in the pipeline."""
    name: str
    status: str = "pending"  # pending, running, completed, failed
    progress: int = 0
    total: int = 0
    processed: int = 0
    errors: int = 0
    error_message: Optional[str] = None
    throughput: Optional[float] = None
    eta_seconds: Optional[float] = None
    last_progress_at: Optional[float] = None


@dataclass
class PipelineState:
    """State for the entire pipeline."""
    pipeline_id: str
    status: str = "pending"  # pending, running, completed, failed
    operations: list[OperationState] = field(default_factory=list)
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    error: Optional[str] = None


class PipelineService:
    """
    Orchestrates sync→extract→embed pipeline operations.

    Manages pipeline state, tracks progress, and logs activity.
    """

    # Class-level storage for active pipelines
    _active_pipelines: dict[str, PipelineState] = {}

    def __init__(self, db: Database):
        self.db = db
        self.pipeline_id = str(uuid.uuid4())
        self.state = PipelineState(pipeline_id=self.pipeline_id)

        # Pause/cancel support
        self.pause_event = threading.Event()
        self.pause_event.set()  # Default: not paused
        self._cancel_flag = False

        # Register this pipeline
        PipelineService._active_pipelines[self.pipeline_id] = self.state

    def _update_throughput(self, op_state: OperationState, item_start_time: float) -> None:
        """Update EWMA throughput and ETA for an operation."""
        elapsed = time.time() - item_start_time
        if elapsed <= 0:
            return

        current_rate = 1.0 / elapsed

        if op_state.processed >= 10:
            previous = op_state.throughput or current_rate
            op_state.throughput = 0.3 * current_rate + 0.7 * previous
        else:
            op_state.throughput = current_rate

        remaining = op_state.total - op_state.processed
        if op_state.throughput and op_state.throughput > 0:
            op_state.eta_seconds = remaining / op_state.throughput

        op_state.last_progress_at = time.time()

    def check_stall(self, op_state: OperationState) -> None:
        """Detect stalled operations (no progress for >60s)."""
        if (
            op_state.last_progress_at is not None
            and op_state.status == "running"
            and time.time() - op_state.last_progress_at > 60
        ):
            op_state.status = "stalled"

    @classmethod
    def get_pipeline_status(cls, pipeline_id: str) -> Optional[dict]:
        """Get the current status of a pipeline."""
        state = cls._active_pipelines.get(pipeline_id)
        if not state:
            return None

        return asdict(state)

    @classmethod
    def list_active_pipelines(cls) -> list[dict]:
        """List all tracked pipelines (active and recently completed)."""
        return [asdict(s) for s in cls._active_pipelines.values()]

    def run(
        self,
        operations: list[str],
        sync_days: int = 7,
        extract_limit: int = 100,
        embed_limit: int = 100,
        progress_callback: Optional[Callable] = None
    ) -> dict:
        """
        Run the pipeline with specified operations.

        Args:
            operations: List of operations to run (e.g., ["sync", "extract", "embed"])
            sync_days: Days to look back for sync operation
            extract_limit: Maximum papers to extract
            embed_limit: Maximum papers to embed
            progress_callback: Optional callback for progress updates

        Returns:
            Final pipeline state as dict
        """
        self.state.status = "running"
        self.state.started_at = datetime.now().isoformat()

        # Initialize operation states
        for op_name in operations:
            self.state.operations.append(OperationState(name=op_name))

        # Log pipeline start
        self.db.log_activity(
            event_type="pipeline_event",
            entity_type="pipeline",
            entity_id=self.pipeline_id,
            details={
                "action": "started",
                "operations": operations,
                "sync_days": sync_days,
                "extract_limit": extract_limit,
                "embed_limit": embed_limit
            }
        )

        logger.info("pipeline_started", pipeline_id=self.pipeline_id, operations=operations)

        try:
            # Run each operation in sequence
            for i, op_name in enumerate(operations):
                op_state = self.state.operations[i]

                # Check for cancellation
                if self._cancel_flag:
                    op_state.status = "failed"
                    op_state.error_message = "Cancelled"
                    self.state.status = "failed"
                    self.state.error = "Job cancelled"
                    break

                if op_name == "sync":
                    self._run_sync(op_state, sync_days, progress_callback)
                elif op_name == "extract":
                    self._run_extract(op_state, extract_limit, progress_callback)
                elif op_name == "embed":
                    self._run_embed(op_state, embed_limit, progress_callback)
                elif op_name == "kg_extract":
                    self._run_kg_extract(op_state, extract_limit, progress_callback)
                elif op_name == "cluster":
                    self._run_cluster(op_state, progress_callback)
                else:
                    op_state.status = "failed"
                    op_state.error_message = f"Unknown operation: {op_name}"
                    logger.warning("unknown_operation", operation=op_name)

                # If operation failed, stop pipeline
                if op_state.status == "failed":
                    self.state.status = "failed"
                    self.state.error = f"Operation '{op_name}' failed: {op_state.error_message}"
                    break

            # Mark as completed if no failures
            if self.state.status != "failed":
                self.state.status = "completed"

        except Exception as e:
            logger.error("pipeline_error", pipeline_id=self.pipeline_id, error=str(e))
            self.state.status = "failed"
            self.state.error = str(e)

            # Log pipeline failure
            self.db.log_activity(
                event_type="pipeline_event",
                entity_type="pipeline",
                entity_id=self.pipeline_id,
                details={
                    "action": "failed",
                    "error": str(e)
                }
            )

        finally:
            self.state.completed_at = datetime.now().isoformat()

            # Log pipeline completion
            if self.state.status == "completed":
                self.db.log_activity(
                    event_type="pipeline_event",
                    entity_type="pipeline",
                    entity_id=self.pipeline_id,
                    details={
                        "action": "completed",
                        "operations": [asdict(op) for op in self.state.operations]
                    }
                )

            logger.info("pipeline_finished", pipeline_id=self.pipeline_id, status=self.state.status)

        return asdict(self.state)

    def _run_sync(
        self,
        op_state: OperationState,
        days: int,
        progress_callback: Optional[Callable]
    ):
        """Run the sync operation."""
        op_state.status = "running"
        logger.info("operation_started", operation="sync", days=days)

        # Log operation start
        self.db.log_activity(
            event_type="pipeline_event",
            entity_type="pipeline",
            entity_id=self.pipeline_id,
            details={"action": "sync_started", "days": days}
        )

        try:
            # Lazy import to avoid circular dependencies
            from src.collectors.arxiv_fetcher import ArxivFetcher

            fetcher = ArxivFetcher(db=self.db)

            # Fetch recent papers
            papers = fetcher.fetch_recent(days=days)

            # Define progress callback for sync
            def sync_progress(paper_id: str, status: str):
                if status == "saved":
                    op_state.processed += 1
                    op_state.progress = int((op_state.processed / max(op_state.total, 1)) * 100)
                    op_state.last_progress_at = time.time()
                    self.check_stall(op_state)
                    if op_state.status == "stalled":
                        op_state.status = "running"
                elif status == "pdf_downloaded":
                    pass  # Already counted in "saved"

                logger.info(
                    "sync_progress",
                    paper_id=paper_id,
                    status=status,
                    processed=op_state.processed
                )

                if progress_callback:
                    progress_callback(self.pipeline_id, asdict(self.state))

            # Sync papers
            stats = fetcher.sync_papers(
                papers=papers,
                download_pdfs=True,
                progress_callback=sync_progress
            )

            op_state.total = stats["new"] + stats["updated"] + stats["skipped"]
            op_state.processed = stats["new"] + stats["updated"]
            op_state.errors = stats.get("pdf_failed", 0)
            op_state.status = "completed"
            op_state.progress = 100

            logger.info("operation_completed", operation="sync", stats=stats)

            # Log operation completion
            self.db.log_activity(
                event_type="pipeline_event",
                entity_type="pipeline",
                entity_id=self.pipeline_id,
                details={"action": "sync_completed", "stats": stats}
            )

        except Exception as e:
            logger.error("sync_failed", error=str(e))
            op_state.status = "failed"
            op_state.error_message = str(e)
            op_state.errors += 1

            # Log operation failure
            self.db.log_activity(
                event_type="pipeline_event",
                entity_type="pipeline",
                entity_id=self.pipeline_id,
                details={"action": "sync_failed", "error": str(e)}
            )

    def _run_extract(
        self,
        op_state: OperationState,
        limit: int,
        progress_callback: Optional[Callable]
    ):
        """Run the extract operation."""
        op_state.status = "running"
        logger.info("operation_started", operation="extract", limit=limit)

        # Log operation start
        self.db.log_activity(
            event_type="pipeline_event",
            entity_type="pipeline",
            entity_id=self.pipeline_id,
            details={"action": "extract_started", "limit": limit}
        )

        try:
            # Lazy import to avoid circular dependencies
            from src.extractors.pdf_extractor import PDFExtractor

            extractor = PDFExtractor(db=self.db)

            # Get papers pending extraction
            papers = self.db.get_papers_by_status(
                extraction_status="pending",
                limit=limit
            )

            # Also get failed papers (retry them)
            failed_papers = self.db.get_papers_by_status(
                extraction_status="failed",
                limit=limit // 2
            )

            paper_ids = [p.id for p in papers] + [p.id for p in failed_papers]
            op_state.total = len(paper_ids)

            # Define progress callback for extraction
            def extract_progress(paper_id: str, status: str):
                if status in ["completed", "failed"]:
                    op_state.processed += 1
                    if status == "failed":
                        op_state.errors += 1
                    op_state.progress = int((op_state.processed / max(op_state.total, 1)) * 100)
                    op_state.last_progress_at = time.time()
                    self.check_stall(op_state)
                    if op_state.status == "stalled":
                        op_state.status = "running"

                    logger.info(
                        "extract_progress",
                        paper_id=paper_id,
                        status=status,
                        processed=op_state.processed,
                        total=op_state.total
                    )

                    if progress_callback:
                        progress_callback(self.pipeline_id, asdict(self.state))

            # Batch process papers
            stats = extractor.batch_process(
                paper_ids=paper_ids,
                progress_callback=extract_progress
            )

            op_state.status = "completed"
            op_state.progress = 100

            logger.info("operation_completed", operation="extract", stats=stats)

            # Log operation completion
            self.db.log_activity(
                event_type="pipeline_event",
                entity_type="pipeline",
                entity_id=self.pipeline_id,
                details={"action": "extract_completed", "stats": stats}
            )

        except Exception as e:
            logger.error("extract_failed", error=str(e))
            op_state.status = "failed"
            op_state.error_message = str(e)
            op_state.errors += 1

            # Log operation failure
            self.db.log_activity(
                event_type="pipeline_event",
                entity_type="pipeline",
                entity_id=self.pipeline_id,
                details={"action": "extract_failed", "error": str(e)}
            )

    def _run_embed(
        self,
        op_state: OperationState,
        limit: int,
        progress_callback: Optional[Callable]
    ):
        """Run the embed operation."""
        op_state.status = "running"
        logger.info("operation_started", operation="embed", limit=limit)

        # Log operation start
        self.db.log_activity(
            event_type="pipeline_event",
            entity_type="pipeline",
            entity_id=self.pipeline_id,
            details={"action": "embed_started", "limit": limit}
        )

        try:
            # Lazy import to avoid circular dependencies
            from src.embedders.embedder import Embedder

            embedder = Embedder(db=self.db)

            # Get papers ready for embedding (extraction completed, embedding pending)
            papers = self.db.get_papers_by_status(
                extraction_status="completed",
                embedding_status="pending",
                limit=limit
            )

            paper_ids = [p.id for p in papers]
            op_state.total = len(paper_ids)

            # Define progress callback for embedding
            def embed_progress(paper_id: str, status: str):
                if status in ["completed", "failed"]:
                    op_state.processed += 1
                    if status == "failed":
                        op_state.errors += 1
                    op_state.progress = int((op_state.processed / max(op_state.total, 1)) * 100)
                    op_state.last_progress_at = time.time()
                    self.check_stall(op_state)
                    if op_state.status == "stalled":
                        op_state.status = "running"

                    logger.info(
                        "embed_progress",
                        paper_id=paper_id,
                        status=status,
                        processed=op_state.processed,
                        total=op_state.total
                    )

                    if progress_callback:
                        progress_callback(self.pipeline_id, asdict(self.state))

            # Batch process papers
            stats = embedder.batch_process(
                paper_ids=paper_ids,
                progress_callback=embed_progress
            )

            op_state.status = "completed"
            op_state.progress = 100

            logger.info("operation_completed", operation="embed", stats=stats)

            # Log operation completion
            self.db.log_activity(
                event_type="pipeline_event",
                entity_type="pipeline",
                entity_id=self.pipeline_id,
                details={"action": "embed_completed", "stats": stats}
            )

        except Exception as e:
            logger.error("embed_failed", error=str(e))
            op_state.status = "failed"
            op_state.error_message = str(e)
            op_state.errors += 1

            # Log operation failure
            self.db.log_activity(
                event_type="pipeline_event",
                entity_type="pipeline",
                entity_id=self.pipeline_id,
                details={"action": "embed_failed", "error": str(e)}
            )

    def _run_kg_extract(
        self,
        op_state: OperationState,
        limit: int,
        progress_callback: Optional[Callable]
    ):
        """Run the knowledge graph extraction operation."""
        op_state.status = "running"
        logger.info("operation_started", operation="kg_extract", limit=limit)

        # Log operation start
        self.db.log_activity(
            event_type="pipeline_event",
            entity_type="pipeline",
            entity_id=self.pipeline_id,
            details={"action": "kg_extract_started", "limit": limit}
        )

        try:
            # Lazy import to avoid circular dependencies
            from src.services.kg_service import KGService

            kg_service = KGService(self.db)

            # Get papers with extraction completed but kg pending
            papers = self.db.get_papers_by_kg_status("pending", limit)
            op_state.total = len(papers)

            # Process papers in batches for parallel LLM extraction + batched embed/flush
            BATCH_SIZE = 4
            for batch_start in range(0, len(papers), BATCH_SIZE):
                self.pause_event.wait()  # Block if paused
                if self._cancel_flag:
                    break

                batch = papers[batch_start:batch_start + BATCH_SIZE]
                batch_ids = [p.id for p in batch]

                self.check_stall(op_state)
                item_start = time.time()

                try:
                    batch_results = kg_service.build_from_papers_batch(batch_ids)
                    for res in batch_results:
                        if res.get("status") == "completed":
                            op_state.processed += 1
                        else:
                            op_state.errors += 1
                except Exception as batch_err:
                    logger.error(
                        "kg_extract_batch_failed",
                        paper_ids=batch_ids,
                        error=str(batch_err)
                    )
                    op_state.errors += len(batch)

                self._update_throughput(op_state, item_start)
                if op_state.status == "stalled":
                    op_state.status = "running"

                op_state.progress = int((op_state.processed + op_state.errors) / max(op_state.total, 1) * 100)

                if progress_callback:
                    progress_callback(self.pipeline_id, asdict(self.state))

            op_state.status = "completed"
            op_state.progress = 100

            stats = {"total": op_state.total, "processed": op_state.processed, "errors": op_state.errors}
            logger.info("operation_completed", operation="kg_extract", stats=stats)

            # Log operation completion
            self.db.log_activity(
                event_type="pipeline_event",
                entity_type="pipeline",
                entity_id=self.pipeline_id,
                details={"action": "kg_extract_completed", "stats": stats}
            )

        except Exception as e:
            logger.error("kg_extract_failed", error=str(e))
            op_state.status = "failed"
            op_state.error_message = str(e)
            op_state.errors += 1

            # Log operation failure
            self.db.log_activity(
                event_type="pipeline_event",
                entity_type="pipeline",
                entity_id=self.pipeline_id,
                details={"action": "kg_extract_failed", "error": str(e)}
            )

    def _run_cluster(
        self,
        op_state: OperationState,
        progress_callback: Optional[Callable]
    ):
        """Run the clustering operation."""
        op_state.status = "running"
        logger.info("operation_started", operation="cluster")

        # Log operation start
        self.db.log_activity(
            event_type="pipeline_event",
            entity_type="pipeline",
            entity_id=self.pipeline_id,
            details={"action": "cluster_started"}
        )

        try:
            # Lazy import to avoid circular dependencies
            from src.services.cluster_service import ClusterService

            cluster_service = ClusterService(self.db)

            # Run clustering
            op_state.total = 2  # Two steps: cluster_nodes + refresh_stale_summaries

            cluster_stats = cluster_service.cluster_nodes()
            op_state.processed = 1
            op_state.progress = 50

            if progress_callback:
                progress_callback(self.pipeline_id, asdict(self.state))

            # Refresh stale summaries
            summary_stats = cluster_service.refresh_stale_summaries()
            op_state.processed = 2
            op_state.progress = 100

            if progress_callback:
                progress_callback(self.pipeline_id, asdict(self.state))

            op_state.status = "completed"

            stats = {"cluster": cluster_stats, "summaries": summary_stats}
            logger.info("operation_completed", operation="cluster", stats=stats)

            # Log operation completion
            self.db.log_activity(
                event_type="pipeline_event",
                entity_type="pipeline",
                entity_id=self.pipeline_id,
                details={"action": "cluster_completed", "stats": stats}
            )

        except Exception as e:
            logger.error("cluster_failed", error=str(e))
            op_state.status = "failed"
            op_state.error_message = str(e)
            op_state.errors += 1

            # Log operation failure
            self.db.log_activity(
                event_type="pipeline_event",
                entity_type="pipeline",
                entity_id=self.pipeline_id,
                details={"action": "cluster_failed", "error": str(e)}
            )
