"""
Observability service for monitoring system health and metrics.

Provides structured logging, metrics collection, and health checking for the ArXiv knowledge base system.
"""

import logging
import structlog
from datetime import datetime, timedelta
from typing import Optional, Dict, Any

from config.settings import settings
from src.storage.database import Database
from src.storage.vector_store import VectorStore


def setup_logging(level: Optional[str] = None, format: Optional[str] = None) -> None:
    """
    Configure structlog for structured logging.

    Args:
        level: Log level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        format: Output format ('json' or 'console')
    """
    log_level = level or settings.log_level
    log_format = format or settings.log_format

    # Configure processors based on format
    processors = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]

    if log_format == "json":
        processors.append(structlog.processors.JSONRenderer())
    else:
        processors.extend([
            structlog.dev.ConsoleRenderer(colors=True),
        ])

    structlog.configure(
        processors=processors,
        wrapper_class=structlog.make_filtering_bound_logger(
            getattr(logging, log_level.upper(), logging.INFO)
        ),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )


# Initialize logging at module level
setup_logging()
logger = structlog.get_logger(__name__)


class MetricsCollector:
    """Collects system metrics from database and vector store."""

    def __init__(self, database: Database):
        """
        Initialize metrics collector.

        Args:
            database: Database instance for querying stats
        """
        self.database = database
        self.logger = structlog.get_logger(__name__)

    def get_metrics(self) -> Dict[str, Any]:
        """
        Collect current system metrics.

        Returns:
            Dictionary containing:
                - pipeline: papers_pending_extraction, papers_pending_embedding, last_sync_at, errors_last_24h
                - research_room: total_items, items_last_24h, active_experiments, active_agents
        """
        self.logger.info("collecting_metrics")

        metrics = {
            "pipeline": self._get_pipeline_metrics(),
            "research_room": self._get_research_room_metrics(),
            "timestamp": datetime.now().isoformat()
        }

        self.logger.info("metrics_collected", metrics=metrics)
        return metrics

    def _get_pipeline_metrics(self) -> Dict[str, Any]:
        """Get pipeline-related metrics."""
        pipeline_metrics = {}

        try:
            # Get sync state
            sync_state = self.database.get_sync_state()
            pipeline_metrics["last_sync_at"] = sync_state.last_sync_date
            pipeline_metrics["sync_status"] = sync_state.sync_status
            pipeline_metrics["papers_fetched_total"] = sync_state.papers_fetched

            # Get paper statuses from database stats
            stats = self.database.get_stats()

            # Papers pending extraction
            extraction_status = stats.get("by_extraction_status", {})
            pipeline_metrics["papers_pending_extraction"] = extraction_status.get("pending", 0)
            pipeline_metrics["papers_extraction_failed"] = extraction_status.get("failed", 0)
            pipeline_metrics["papers_extraction_completed"] = extraction_status.get("completed", 0)

            # Papers pending embedding
            embedding_status = stats.get("by_embedding_status", {})
            pipeline_metrics["papers_pending_embedding"] = embedding_status.get("pending", 0)
            pipeline_metrics["papers_embedding_failed"] = embedding_status.get("failed", 0)
            pipeline_metrics["papers_embedding_completed"] = embedding_status.get("completed", 0)

            # Get errors from activity_log (last 24h)
            try:
                errors_24h = self._count_errors_last_24h()
                pipeline_metrics["errors_last_24h"] = errors_24h
            except Exception as e:
                self.logger.warning("failed_to_count_errors", error=str(e))
                pipeline_metrics["errors_last_24h"] = 0

        except Exception as e:
            self.logger.error("failed_to_get_pipeline_metrics", error=str(e))
            pipeline_metrics["error"] = str(e)

        return pipeline_metrics

    def _get_research_room_metrics(self) -> Dict[str, Any]:
        """Get research room metrics."""
        research_metrics = {}

        try:
            stats = self.database.get_stats()

            # Total items (papers + chunks)
            total_papers = stats.get("total_papers", 0)
            total_chunks = stats.get("total_chunks", 0)
            total_enriched_chunks = stats.get("total_enriched_chunks", 0)

            research_metrics["total_items"] = total_papers + total_chunks + total_enriched_chunks
            research_metrics["total_papers"] = total_papers
            research_metrics["total_chunks"] = total_chunks
            research_metrics["total_enriched_chunks"] = total_enriched_chunks

            # Items in last 24h
            try:
                items_24h = self._count_items_last_24h()
                research_metrics["items_last_24h"] = items_24h
            except Exception as e:
                self.logger.warning("failed_to_count_items_24h", error=str(e))
                research_metrics["items_last_24h"] = 0

            # Placeholder for experiments and agents (would come from activity_log or separate tables)
            research_metrics["active_experiments"] = 0
            research_metrics["active_agents"] = 0

            # Additional useful stats
            research_metrics["categories"] = len(stats.get("by_category", {}))
            research_metrics["key_results_count"] = stats.get("key_results_count", 0)

        except Exception as e:
            self.logger.error("failed_to_get_research_room_metrics", error=str(e))
            research_metrics["error"] = str(e)

        return research_metrics

    def _count_errors_last_24h(self) -> int:
        """Count errors from activity_log in the last 24 hours."""
        try:
            cutoff_time = (datetime.now() - timedelta(hours=24)).isoformat()

            with self.database._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT COUNT(*) as count FROM activity_log
                    WHERE event_type IN ('error', 'failed', 'extraction_failed', 'embedding_failed')
                    AND timestamp >= ?
                """, (cutoff_time,))
                row = cursor.fetchone()
                return row["count"] if row else 0
        except Exception:
            # Table might not exist yet
            return 0

    def _count_items_last_24h(self) -> int:
        """Count papers created in the last 24 hours."""
        try:
            cutoff_time = (datetime.now() - timedelta(hours=24)).isoformat()

            with self.database._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT COUNT(*) as count FROM papers
                    WHERE created_at >= ?
                """, (cutoff_time,))
                row = cursor.fetchone()
                return row["count"] if row else 0
        except Exception as e:
            self.logger.warning("failed_to_count_items_24h", error=str(e))
            return 0


class HealthChecker:
    """Performs health checks on system components."""

    def __init__(
        self,
        database: Database,
        vector_store: Optional[VectorStore] = None,
        embedding_model_name: Optional[str] = None
    ):
        """
        Initialize health checker.

        Args:
            database: Database instance to check
            vector_store: Optional vector store instance to check
            embedding_model_name: Optional embedding model name to verify
        """
        self.database = database
        self.vector_store = vector_store
        self.embedding_model_name = embedding_model_name or settings.embedding_model
        self.logger = structlog.get_logger(__name__)

    def check(self) -> Dict[str, Any]:
        """
        Run health checks on all components.

        Returns:
            Dictionary containing:
                - status: "healthy", "degraded", or "unhealthy"
                - components: dict with status for each component
                - timestamp: ISO timestamp of check
        """
        self.logger.info("running_health_check")

        components = {
            "database": self._check_database(),
            "vector_store": self._check_vector_store(),
            "embedding_model": self._check_embedding_model(),
            "pipeline": self._check_pipeline()
        }

        # Determine overall status
        statuses = [comp["status"] for comp in components.values()]
        if all(s == "up" for s in statuses):
            overall_status = "healthy"
        elif any(s == "down" for s in statuses):
            overall_status = "unhealthy"
        else:
            overall_status = "degraded"

        result = {
            "status": overall_status,
            "components": components,
            "timestamp": datetime.now().isoformat()
        }

        self.logger.info("health_check_completed", status=overall_status)
        return result

    def _check_database(self) -> Dict[str, Any]:
        """Check database connectivity and basic operations."""
        try:
            with self.database._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT 1")
                result = cursor.fetchone()

                if result and result[0] == 1:
                    # Additional check: get table count
                    cursor.execute("""
                        SELECT COUNT(*) FROM sqlite_master
                        WHERE type='table'
                    """)
                    table_count = cursor.fetchone()[0]

                    return {
                        "status": "up",
                        "details": {
                            "type": "sqlite",
                            "path": str(self.database.db_path),
                            "tables": table_count,
                            "message": "Database is operational"
                        }
                    }
        except Exception as e:
            self.logger.error("database_health_check_failed", error=str(e))
            return {
                "status": "down",
                "details": {
                    "error": str(e),
                    "message": "Database check failed"
                }
            }

        return {
            "status": "down",
            "details": {"message": "Database query returned unexpected result"}
        }

    def _check_vector_store(self) -> Dict[str, Any]:
        """Check vector store connectivity."""
        if self.vector_store is None:
            return {
                "status": "up",
                "details": {
                    "message": "Vector store not configured (optional)"
                }
            }

        try:
            # Probe by counting rows
            count = self.vector_store.count_chunks()
            enriched_count = self.vector_store.count_enriched_chunks()

            return {
                "status": "up",
                "details": {
                    "type": "lancedb",
                    "path": str(self.vector_store.db_path),
                    "chunks": count,
                    "enriched_chunks": enriched_count,
                    "message": "Vector store is operational"
                }
            }
        except Exception as e:
            self.logger.error("vector_store_health_check_failed", error=str(e))
            return {
                "status": "down",
                "details": {
                    "error": str(e),
                    "message": "Vector store check failed"
                }
            }

    def _check_embedding_model(self) -> Dict[str, Any]:
        """Check if embedding model is configured."""
        if not self.embedding_model_name:
            return {
                "status": "down",
                "details": {
                    "message": "Embedding model not configured"
                }
            }

        return {
            "status": "up",
            "details": {
                "model": self.embedding_model_name,
                "dimension": settings.embedding_dimension,
                "message": "Embedding model configured"
            }
        }

    def _check_pipeline(self) -> Dict[str, Any]:
        """Check pipeline status via sync_state."""
        try:
            sync_state = self.database.get_sync_state()

            # Consider pipeline healthy if not in 'failed' state
            is_healthy = sync_state.sync_status != "failed"

            return {
                "status": "up" if is_healthy else "down",
                "details": {
                    "sync_status": sync_state.sync_status,
                    "last_sync": sync_state.last_sync_date,
                    "papers_fetched": sync_state.papers_fetched,
                    "message": f"Pipeline is {sync_state.sync_status}"
                }
            }
        except Exception as e:
            self.logger.error("pipeline_health_check_failed", error=str(e))
            return {
                "status": "down",
                "details": {
                    "error": str(e),
                    "message": "Pipeline check failed"
                }
            }
