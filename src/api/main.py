from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query, Path
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel, Field
from typing import Optional
from pathlib import Path as FilePath
import asyncio

from config.settings import settings
from src.storage.database import Database
from src.embedders.embedder import Embedder
from src.storage.vector_store import VectorStore
from src.services.observability import MetricsCollector, HealthChecker
from src.services.pipeline_service import PipelineService
from src.services.job_queue import JobQueueManager
from src.models.job import CreateJobRequest as CreateJobReq, ReorderRequest, JobResponse, JobListResponse
from src.services.research_service import ResearchService
from src.services.experiment_service import ExperimentService
from src.services.kg_service import KGService
from src.services.cluster_service import ClusterService
from src.services.gap_detector import GapDetector
from src.services.agent_service import AgentService
from src.services.agent_loop import AgentLoop
from src.services.llm_provider import get_llm_provider
from src.services.orchestrator_service import OrchestratorService
from src.services.orchestrator_loop import OrchestratorLoop
from src.ui.routes import router as ui_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup/shutdown lifecycle."""
    db = get_db()
    db.prune_old_jobs(days=30)
    # Initialize job queue (triggers restart recovery)
    get_job_queue()
    yield


app = FastAPI(
    title="arXiv Knowledge Base API",
    description="API for searching and retrieving ML/LLM research papers from arXiv",
    version="0.1.0",
    lifespan=lifespan,
)

# Mount static files and UI router
from fastapi.staticfiles import StaticFiles
app.mount("/ui/static", StaticFiles(directory=str(settings.static_dir)), name="static")
app.include_router(ui_router)

# Initialize services (lazy loading)
_db: Optional[Database] = None
_embedder: Optional[Embedder] = None
_vector_store: Optional[VectorStore] = None
_research_service: Optional[ResearchService] = None
_experiment_service: Optional[ExperimentService] = None
_kg_service: Optional[KGService] = None
_cluster_service: Optional[ClusterService] = None
_gap_detector: Optional[GapDetector] = None
_agent_service: Optional[AgentService] = None
_orchestrator_service: Optional[OrchestratorService] = None
_orchestrator_loop: Optional[OrchestratorLoop] = None
_active_agent_loops: dict[str, AgentLoop] = {}
_job_queue: Optional[JobQueueManager] = None


def get_job_queue() -> JobQueueManager:
    global _job_queue
    if _job_queue is None:
        _job_queue = JobQueueManager(get_db())
    return _job_queue


def get_db() -> Database:
    global _db
    if _db is None:
        _db = Database()
    return _db


def get_embedder() -> Embedder:
    global _embedder
    if _embedder is None:
        _embedder = Embedder()
    return _embedder


def get_vector_store() -> VectorStore:
    global _vector_store
    if _vector_store is None:
        _vector_store = VectorStore()
    return _vector_store


def get_research_service() -> ResearchService:
    global _research_service
    if _research_service is None:
        _research_service = ResearchService(get_db(), get_vector_store())
    return _research_service


def get_experiment_service() -> ExperimentService:
    global _experiment_service
    if _experiment_service is None:
        _experiment_service = ExperimentService(get_db(), get_research_service())
    return _experiment_service


def get_kg_service() -> KGService:
    global _kg_service
    if _kg_service is None:
        _kg_service = KGService(get_db(), get_vector_store(), get_embedder())
    return _kg_service


def get_cluster_service() -> ClusterService:
    global _cluster_service
    if _cluster_service is None:
        _cluster_service = ClusterService(get_db(), get_vector_store(), embedder=get_embedder())
    return _cluster_service


def get_gap_detector() -> GapDetector:
    global _gap_detector
    if _gap_detector is None:
        _gap_detector = GapDetector(get_db(), get_embedder(), get_vector_store())
    return _gap_detector


def get_agent_service() -> AgentService:
    global _agent_service
    if _agent_service is None:
        _agent_service = AgentService(get_db())
    return _agent_service


def get_orchestrator_service() -> OrchestratorService:
    global _orchestrator_service
    if _orchestrator_service is None:
        _orchestrator_service = OrchestratorService(get_db(), get_agent_service())
    return _orchestrator_service


def get_orchestrator_loop() -> OrchestratorLoop:
    global _orchestrator_loop
    if _orchestrator_loop is None:
        _orchestrator_loop = OrchestratorLoop(
            db=get_db(),
            orchestrator_service=get_orchestrator_service(),
            agent_service=get_agent_service(),
            research_service=get_research_service(),
            experiment_service=get_experiment_service(),
            kg_service=get_kg_service(),
            llm=get_llm_provider(),
        )
    return _orchestrator_loop


# Request/Response Models
class SearchQuery(BaseModel):
    query: str = Field(..., description="Search query")
    categories: Optional[list[str]] = Field(None, description="Filter by categories")
    date_from: Optional[str] = Field(None, description="Filter papers from date (YYYY-MM-DD)")
    date_to: Optional[str] = Field(None, description="Filter papers to date (YYYY-MM-DD)")
    limit: int = Field(10, ge=1, le=100, description="Maximum results")
    models: Optional[list[str]] = Field(None, description="Filter by model names")
    benchmarks: Optional[list[str]] = Field(None, description="Filter by benchmark names")
    techniques: Optional[list[str]] = Field(None, description="Filter by techniques")
    contribution_type: Optional[str] = Field(None, description="Filter by contribution type")
    chunk_level: Optional[str] = Field(None, description="Filter by chunk level")


class HybridSearchQuery(SearchQuery):
    vector_weight: float = Field(0.7, ge=0, le=1, description="Weight for vector search")


class PaperResponse(BaseModel):
    id: str
    title: str
    abstract: str
    authors: list[str]
    categories: list[str]
    primary_category: str
    published_date: str
    updated_date: Optional[str]
    doi: Optional[str]
    pdf_url: Optional[str]
    extraction_status: str
    embedding_status: str


class SearchResult(BaseModel):
    paper_id: str
    title: str
    content: str
    chunk_type: str
    authors: str
    primary_category: str
    published_date: str
    score: float


class FilterQuery(BaseModel):
    categories: Optional[list[str]] = None
    authors: Optional[list[str]] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    limit: int = Field(50, ge=1, le=500)


class StatsResponse(BaseModel):
    total_papers: int
    total_chunks: int
    by_extraction_status: dict
    by_embedding_status: dict
    by_category: dict


class PipelineRunRequest(BaseModel):
    operations: list[str] = Field(default=["sync", "extract", "embed"])
    sync_days: int = Field(default=7)
    extract_limit: int = Field(default=100)
    embed_limit: int = Field(default=100)


class CreateResearchItemRequest(BaseModel):
    agent_id: str
    item_type: str = Field(..., pattern="^(idea|critique|proposal|result|directive)$")
    title: str
    content: str
    parent_id: Optional[str] = None
    tags: Optional[list[str]] = None
    referenced_papers: Optional[list[str]] = None


class UpdateResearchItemRequest(BaseModel):
    status: Optional[str] = None
    tags: Optional[list[str]] = None


class ResearchSearchRequest(BaseModel):
    query: str
    item_types: Optional[list[str]] = None
    status: Optional[str] = None
    limit: int = Field(default=10, ge=1, le=100)


class CreateExperimentRequest(BaseModel):
    agent_id: str
    proposal_item_id: str
    hypothesis: str
    methodology: str
    config: Optional[dict] = None


class ClaimExperimentRequest(BaseModel):
    agent_id: str


class StartExperimentRequest(BaseModel):
    agent_id: str


class CompleteExperimentRequest(BaseModel):
    agent_id: str
    results_data: dict
    conclusions: str


class FailExperimentRequest(BaseModel):
    agent_id: str
    error_message: str


class TraverseRequest(BaseModel):
    start_node_id: str
    relation_types: Optional[list[str]] = None
    max_depth: int = Field(default=2, ge=1, le=5)
    min_confidence: float = Field(default=0.5, ge=0, le=1)


class GapRequest(BaseModel):
    topic: Optional[str] = None
    gap_types: Optional[list[str]] = None


class CompareRequest(BaseModel):
    method_ids: list[str]


class KGBuildRequest(BaseModel):
    paper_id: str


# Endpoints
@app.get("/")
async def root():
    """API root endpoint."""
    return {
        "name": "arXiv Knowledge Base API",
        "version": "0.1.0",
        "docs": "/docs"
    }


@app.post("/search")
async def semantic_search(query: SearchQuery):
    """
    Semantic search across papers using embeddings.

    Returns matching chunks with similarity scores.
    Supports advanced filtering by models, benchmarks, techniques, etc.
    """
    embedder = get_embedder()
    db = get_db()

    # Use enriched search if entity filters provided
    use_enriched = any([query.models, query.benchmarks, query.techniques,
                        query.contribution_type, query.chunk_level])

    if use_enriched:
        query_embedding = embedder.embed_query(query.query)
        vs = get_vector_store()
        results = vs.search_enriched(
            query_embedding=query_embedding,
            limit=query.limit,
            models=query.models,
            benchmarks=query.benchmarks,
            techniques=query.techniques,
            contribution_types=[query.contribution_type] if query.contribution_type else None,
            chunk_levels=[query.chunk_level] if query.chunk_level else None,
            categories=query.categories,
            date_from=query.date_from,
            date_to=query.date_to
        )

        # Add completeness indicator
        stats = db.get_stats()
        total = stats["total_papers"]
        extracted = stats["by_extraction_status"].get("completed", 0)
        embedded = stats["by_embedding_status"].get("completed", 0)

        # Log search activity
        db.log_activity(
            "search",
            entity_type="paper",
            details={
                "query": query.query,
                "results": len(results),
                "filters": {
                    "models": query.models,
                    "benchmarks": query.benchmarks,
                    "techniques": query.techniques,
                    "contribution_type": query.contribution_type,
                    "chunk_level": query.chunk_level
                }
            }
        )

        return {
            "results": results,
            "completeness": {
                "total_papers": total,
                "extracted_papers": extracted,
                "embedded_papers": embedded,
                "extraction_pct": round(extracted / total * 100, 1) if total > 0 else 0,
                "embedding_pct": round(embedded / total * 100, 1) if total > 0 else 0
            },
            "total": len(results)
        }
    else:
        # Original search path
        results = embedder.search(
            query=query.query,
            limit=query.limit,
            categories=query.categories,
            date_from=query.date_from,
            date_to=query.date_to
        )

        # Add completeness
        stats = db.get_stats()
        total = stats["total_papers"]
        extracted = stats["by_extraction_status"].get("completed", 0)
        embedded = stats["by_embedding_status"].get("completed", 0)

        # Log search activity
        db.log_activity(
            "search",
            entity_type="paper",
            details={"query": query.query, "results": len(results)}
        )

        return {
            "results": [
                {
                    "paper_id": r["paper_id"],
                    "title": r["title"],
                    "content": r["content"],
                    "chunk_type": r["chunk_type"],
                    "authors": r["authors"],
                    "primary_category": r["primary_category"],
                    "published_date": r["published_date"],
                    "score": r["score"]
                }
                for r in results
            ],
            "completeness": {
                "total_papers": total,
                "extracted_papers": extracted,
                "embedded_papers": embedded,
                "extraction_pct": round(extracted / total * 100, 1) if total > 0 else 0,
                "embedding_pct": round(embedded / total * 100, 1) if total > 0 else 0
            },
            "total": len(results)
        }


@app.post("/search/hybrid", response_model=list[SearchResult])
async def hybrid_search(query: HybridSearchQuery):
    """
    Hybrid search combining semantic and full-text search.
    """
    embedder = get_embedder()

    results = embedder.search_hybrid(
        query=query.query,
        limit=query.limit,
        vector_weight=query.vector_weight
    )

    return [
        SearchResult(
            paper_id=r["paper_id"],
            title=r["title"],
            content=r["content"],
            chunk_type=r["chunk_type"],
            authors=r["authors"],
            primary_category=r["primary_category"],
            published_date=r["published_date"],
            score=r["score"]
        )
        for r in results
    ]


@app.get("/search/fulltext", response_model=list[PaperResponse])
async def fulltext_search(
    query: str = Query(..., description="Full-text search query"),
    limit: int = Query(20, ge=1, le=100)
):
    """
    Full-text search on paper titles and abstracts.
    """
    db = get_db()
    papers = db.search_fulltext(query, limit)

    return [_paper_to_response(p) for p in papers]


@app.get("/papers/{paper_id}", response_model=PaperResponse)
async def get_paper(paper_id: str = Path(..., description="arXiv paper ID")):
    """
    Get paper details by ID.
    """
    db = get_db()
    paper = db.get_paper(paper_id)

    if not paper:
        raise HTTPException(status_code=404, detail=f"Paper not found: {paper_id}")

    return _paper_to_response(paper)


@app.get("/papers/{paper_id}/chunks")
async def get_paper_chunks(paper_id: str = Path(..., description="arXiv paper ID")):
    """
    Get all text chunks for a paper.
    """
    db = get_db()
    chunks = db.get_chunks_by_paper(paper_id)

    if not chunks:
        raise HTTPException(status_code=404, detail=f"No chunks found for paper: {paper_id}")

    return [
        {
            "chunk_index": c.chunk_index,
            "chunk_type": c.chunk_type,
            "content": c.content,
            "token_count": c.token_count
        }
        for c in chunks
    ]


@app.get("/papers/{paper_id}/markdown", response_class=PlainTextResponse)
async def get_paper_markdown(paper_id: str = Path(..., description="arXiv paper ID")):
    """
    Get extracted markdown text for a paper.
    """
    db = get_db()
    paper = db.get_paper(paper_id)

    if not paper:
        raise HTTPException(status_code=404, detail=f"Paper not found: {paper_id}")

    if not paper.markdown_path:
        raise HTTPException(status_code=404, detail=f"Markdown not available for paper: {paper_id}")

    markdown_path = FilePath(paper.markdown_path)
    if not markdown_path.exists():
        raise HTTPException(status_code=404, detail=f"Markdown file not found")

    with open(markdown_path, "r", encoding="utf-8") as f:
        return f.read()


@app.get("/papers/{paper_id}/pdf")
async def get_paper_pdf(paper_id: str = Path(..., description="arXiv paper ID")):
    """
    Download the original PDF for a paper.
    """
    db = get_db()
    paper = db.get_paper(paper_id)

    if not paper:
        raise HTTPException(status_code=404, detail=f"Paper not found: {paper_id}")

    if not paper.pdf_path:
        raise HTTPException(status_code=404, detail=f"PDF not available for paper: {paper_id}")

    pdf_path = FilePath(paper.pdf_path)
    if not pdf_path.exists():
        raise HTTPException(status_code=404, detail=f"PDF file not found")

    return FileResponse(
        pdf_path,
        media_type="application/pdf",
        filename=f"{paper_id}.pdf"
    )


@app.get("/papers/{paper_id}/similar", response_model=list[dict])
async def get_similar_papers(
    paper_id: str = Path(..., description="arXiv paper ID"),
    limit: int = Query(10, ge=1, le=50)
):
    """
    Find papers similar to a given paper.
    """
    embedder = get_embedder()
    results = embedder.find_similar(paper_id, limit)

    return results


@app.post("/papers/filter", response_model=list[PaperResponse])
async def filter_papers(filters: FilterQuery):
    """
    Filter papers by metadata criteria.
    """
    db = get_db()
    papers = db.filter_papers(
        categories=filters.categories,
        date_from=filters.date_from,
        date_to=filters.date_to,
        limit=filters.limit
    )

    return [_paper_to_response(p) for p in papers]


@app.get("/recent", response_model=list[PaperResponse])
async def get_recent_papers(
    days: int = Query(7, ge=1, le=365, description="Number of days to look back"),
    categories: Optional[str] = Query(None, description="Comma-separated categories"),
    limit: int = Query(50, ge=1, le=500)
):
    """
    Get recently published papers.
    """
    db = get_db()
    category_list = categories.split(",") if categories else None
    papers = db.get_recent_papers(days, category_list, limit)

    return [_paper_to_response(p) for p in papers]


@app.get("/authors/{author_name}", response_model=list[PaperResponse])
async def search_by_author(
    author_name: str = Path(..., description="Author name (partial match)"),
    limit: int = Query(50, ge=1, le=200)
):
    """
    Find papers by author name.
    """
    db = get_db()
    papers = db.search_by_author(author_name, limit)

    return [_paper_to_response(p) for p in papers]


@app.get("/stats")
async def get_stats():
    """
    Get database statistics with completeness indicators.
    """
    db = get_db()
    stats = db.get_stats()
    total = stats["total_papers"]
    extracted = stats["by_extraction_status"].get("completed", 0)
    embedded = stats["by_embedding_status"].get("completed", 0)

    kg_completed = stats.get("by_kg_status", {}).get("completed", 0)

    return {
        "total_papers": total,
        "total_chunks": stats["total_chunks"],
        "total_enriched_chunks": stats.get("total_enriched_chunks", 0),
        "by_extraction_status": stats["by_extraction_status"],
        "by_embedding_status": stats["by_embedding_status"],
        "by_kg_status": stats.get("by_kg_status", {}),
        "by_category": stats["by_category"],
        "completeness": {
            "total_papers": total,
            "extracted_papers": extracted,
            "embedded_papers": embedded,
            "kg_papers": kg_completed,
            "extraction_pct": round(extracted / total * 100, 1) if total > 0 else 0,
            "embedding_pct": round(embedded / total * 100, 1) if total > 0 else 0,
            "kg_pct": round(kg_completed / total * 100, 1) if total > 0 else 0
        }
    }


@app.get("/health")
async def health_check():
    """
    Detailed health check with component status (FR-033).
    """
    db = get_db()
    try:
        vs = get_vector_store()
    except Exception:
        vs = None
    checker = HealthChecker(database=db, vector_store=vs)
    return checker.check()


@app.get("/metrics")
async def get_metrics():
    """
    System metrics: pipeline status, queue depths, processing rates (FR-032).
    """
    db = get_db()
    collector = MetricsCollector(database=db)
    return collector.get_metrics()


@app.get("/activity")
async def get_activity(
    event_type: Optional[str] = Query(None, description="Filter by event type"),
    agent_id: Optional[str] = Query(None, description="Filter by agent ID"),
    limit: int = Query(50, ge=1, le=500),
    since: Optional[str] = Query(None, description="Filter events since ISO timestamp")
):
    """
    Agent activity log (FR-031).
    """
    db = get_db()
    events = db.get_activity_log(
        event_type=event_type,
        agent_id=agent_id,
        limit=limit,
        since=since
    )
    return {"events": events}


# --- Job Tracking Endpoints ---

@app.post("/jobs", status_code=201)
async def create_job(request: CreateJobReq):
    """Create and queue a new job."""
    import uuid
    db = get_db()
    queue = get_job_queue()

    job_id = str(uuid.uuid4())
    name = request.name or ", ".join(request.operations)
    config = request.config.copy() if request.config else {}
    config["operations"] = request.operations

    db.create_job(job_id, name, config, request.operations)
    result = queue.enqueue(job_id)
    return result


@app.get("/jobs")
async def list_jobs(
    status: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    since: Optional[str] = Query(None),
):
    """List jobs with optional filters."""
    db = get_db()
    jobs, total = db.list_jobs(status=status, limit=limit, offset=offset, since=since)
    return {"jobs": jobs, "total": total}


@app.get("/jobs/{job_id}")
async def get_job(job_id: str):
    """Get job details with operations."""
    db = get_db()
    job = db.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@app.post("/jobs/{job_id}/pause")
async def pause_job(job_id: str):
    """Pause a running job."""
    queue = get_job_queue()
    result = queue.pause_job(job_id)
    if not result:
        raise HTTPException(status_code=409, detail="Job is not in a pausable state")
    return result


@app.post("/jobs/{job_id}/resume")
async def resume_job(job_id: str):
    """Resume a paused job."""
    queue = get_job_queue()
    result = queue.resume_job(job_id)
    if not result:
        raise HTTPException(status_code=409, detail="Job is not paused")
    return result


@app.post("/jobs/{job_id}/cancel")
async def cancel_job(job_id: str):
    """Cancel a running, paused, or queued job."""
    queue = get_job_queue()
    result = queue.cancel_job(job_id)
    if not result:
        raise HTTPException(status_code=409, detail="Job is not in a cancellable state")
    return result


@app.put("/jobs/queue/reorder")
async def reorder_queue(request: ReorderRequest):
    """Reorder queued jobs."""
    queue = get_job_queue()
    try:
        queue.reorder_queue(request.job_ids)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    db = get_db()
    jobs = [db.get_job(jid) for jid in request.job_ids]
    return {"queue": [j for j in jobs if j]}


class ProcessPendingRequest(BaseModel):
    stage: str = Field(..., description="Stage to process: extract, embed, or kg_extract")
    limit: int = Field(default=100, ge=1, le=10000, description="Batch size (number of papers to process)")


@app.get("/pipeline/active")
async def list_active_pipelines():
    """List all active and recently completed pipelines."""
    pipelines = PipelineService.list_active_pipelines()
    return {"pipelines": pipelines}


@app.post("/pipeline/process")
async def process_pending(request: ProcessPendingRequest):
    """
    Launch a processing job for a specific pipeline stage.

    Processes pending papers for the given stage with configurable batch size.
    """
    valid_stages = {"extract", "embed", "kg_extract"}
    if request.stage not in valid_stages:
        raise HTTPException(status_code=400, detail=f"Invalid stage. Must be one of: {valid_stages}")

    db = get_db()
    service = PipelineService(db)
    pipeline_id = service.pipeline_id

    asyncio.get_event_loop().run_in_executor(
        None, service.run, [request.stage], 7, request.limit, request.limit
    )

    return {
        "pipeline_id": pipeline_id,
        "status": "started",
        "stage": request.stage,
        "limit": request.limit,
    }


@app.post("/pipeline/run")
async def run_pipeline(request: PipelineRunRequest):
    """
    Run the knowledge base pipeline (sync, extract, embed).

    Executes operations in sequence: sync→extract→embed
    Returns a pipeline ID for tracking progress.
    """
    db = get_db()
    service = PipelineService(db)
    pipeline_id = service.pipeline_id

    # Run in background
    asyncio.get_event_loop().run_in_executor(
        None,
        service.run,
        request.operations,
        request.sync_days,
        request.extract_limit,
        request.embed_limit
    )

    return {
        "pipeline_id": pipeline_id,
        "status": "started",
        "ws_url": f"/ws/pipeline/{pipeline_id}"
    }


@app.get("/pipeline/{pipeline_id}/status")
async def pipeline_status(pipeline_id: str):
    """
    Get the current status of a pipeline run.

    Returns progress, operation states, and any errors.
    """
    status = PipelineService.get_pipeline_status(pipeline_id)
    if not status:
        raise HTTPException(status_code=404, detail="Pipeline not found")
    return status


# --- KB Sync Dashboard Endpoints ---

class SyncDateRangeRequest(BaseModel):
    date_from: str = Field(..., description="Start date YYYY-MM-DD")
    date_to: str = Field(..., description="End date YYYY-MM-DD")


class RetryFailedRequest(BaseModel):
    stage: str = Field(..., description="Pipeline stage: extraction, embedding, or kg")


class RefreshCountsRequest(BaseModel):
    year_from: int = Field(2020, description="Start year")
    year_to: Optional[int] = Field(None, description="End year (default: current)")


@app.get("/stats/heatmap")
async def get_heatmap(
    year_from: Optional[int] = Query(None, description="Start year"),
    year_to: Optional[int] = Query(None, description="End year"),
):
    """Return weekly paper counts for the heatmap visualization."""
    from datetime import datetime as dt, timedelta

    db = get_db()
    local_rows = db.get_weekly_paper_counts(year_from, year_to)
    arxiv_rows = db.get_arxiv_weekly_counts(year_from, year_to)

    # Build arxiv lookup
    arxiv_lookup = {(r["year"], r["week"]): r["count"] for r in arxiv_rows}

    # Compute week start/end dates and merge
    weeks = []
    max_local = 0
    max_arxiv = 0
    years_seen = set()

    for row in local_rows:
        y, w, c = row["year"], row["week"], row["count"]
        years_seen.add(y)
        if c > max_local:
            max_local = c
        arxiv_c = arxiv_lookup.get((y, w))
        if arxiv_c and arxiv_c > max_arxiv:
            max_arxiv = arxiv_c

        # Compute Monday of ISO week
        try:
            jan4 = dt(y, 1, 4)
            start_of_week1 = jan4 - timedelta(days=jan4.isoweekday() - 1)
            monday = start_of_week1 + timedelta(weeks=w - 1)
            sunday = monday + timedelta(days=6)
        except Exception:
            monday = dt(y, 1, 1)
            sunday = dt(y, 1, 7)

        weeks.append({
            "year": y,
            "week": w,
            "local_count": c,
            "arxiv_count": arxiv_c,
            "week_start": monday.strftime("%Y-%m-%d"),
            "week_end": sunday.strftime("%Y-%m-%d"),
        })

    # Also include arxiv-only weeks (no local papers)
    for (y, w), ac in arxiv_lookup.items():
        if not any(wk["year"] == y and wk["week"] == w for wk in weeks):
            years_seen.add(y)
            if ac > max_arxiv:
                max_arxiv = ac
            try:
                jan4 = dt(y, 1, 4)
                start_of_week1 = jan4 - timedelta(days=jan4.isoweekday() - 1)
                monday = start_of_week1 + timedelta(weeks=w - 1)
                sunday = monday + timedelta(days=6)
            except Exception:
                monday = dt(y, 1, 1)
                sunday = dt(y, 1, 7)
            weeks.append({
                "year": y,
                "week": w,
                "local_count": 0,
                "arxiv_count": ac,
                "week_start": monday.strftime("%Y-%m-%d"),
                "week_end": sunday.strftime("%Y-%m-%d"),
            })

    year_range = sorted(years_seen) if years_seen else []

    return {
        "weeks": weeks,
        "year_range": year_range,
        "max_local_count": max_local,
        "max_arxiv_count": max_arxiv,
    }


@app.post("/sync/date-range")
async def sync_date_range(request: SyncDateRangeRequest):
    """Trigger paper sync for a specific date range."""
    db = get_db()
    service = PipelineService(db)
    pipeline_id = service.pipeline_id

    def _run():
        from src.collectors.arxiv_fetcher import ArxivFetcher
        fetcher = ArxivFetcher(db=db)
        papers = fetcher.fetch_date_range(request.date_from, request.date_to)
        fetcher.sync_papers(papers, download_pdfs=True)

    asyncio.get_event_loop().run_in_executor(None, _run)

    return {
        "pipeline_id": pipeline_id,
        "status": "started",
        "ws_url": f"/ws/pipeline/{pipeline_id}",
    }


@app.post("/sync/catch-up")
async def sync_catch_up():
    """Trigger sync from last sync date to today."""
    db = get_db()
    service = PipelineService(db)
    pipeline_id = service.pipeline_id

    asyncio.get_event_loop().run_in_executor(
        None, service.run, ["sync"], 30, 100, 100
    )

    return {
        "pipeline_id": pipeline_id,
        "status": "started",
        "ws_url": f"/ws/pipeline/{pipeline_id}",
    }


@app.post("/pipeline/retry-failed")
async def retry_failed(request: RetryFailedRequest):
    """Reset failed papers at a stage back to pending, then run that stage."""
    db = get_db()

    valid_stages = {"extraction", "embedding", "kg"}
    if request.stage not in valid_stages:
        raise HTTPException(status_code=400, detail=f"Invalid stage. Must be one of: {valid_stages}")

    reset_count = db.reset_failed_papers(request.stage)

    # Map stage to pipeline operation
    stage_to_op = {"extraction": "extract", "embedding": "embed", "kg": "kg_extract"}
    op = stage_to_op[request.stage]

    service = PipelineService(db)
    pipeline_id = service.pipeline_id

    asyncio.get_event_loop().run_in_executor(
        None, service.run, [op], 7, 100, 100
    )

    return {
        "pipeline_id": pipeline_id,
        "reset_count": reset_count,
        "status": "started",
    }


@app.post("/arxiv/refresh-counts")
async def refresh_arxiv_counts(
    year_from: int = Query(2020, description="Start year"),
    year_to: Optional[int] = Query(None, description="End year"),
):
    """Trigger OAI-PMH fetch to update arXiv weekly paper counts."""
    from datetime import datetime as dt

    db = get_db()
    actual_year_to = year_to or dt.now().year

    # Estimate weeks
    weeks_to_fetch = sum(
        52 for _ in range(year_from, actual_year_to + 1)
    )

    def _run():
        from src.collectors.oai_pmh_fetcher import OaiPmhFetcher
        fetcher = OaiPmhFetcher(db=db)
        fetcher.fetch_weekly_counts(year_from, actual_year_to)

    asyncio.get_event_loop().run_in_executor(None, _run)

    return {
        "status": "started",
        "weeks_to_fetch": weeks_to_fetch,
    }


@app.get("/arxiv/counts-status")
async def arxiv_counts_status():
    """Check status of the OAI-PMH count cache."""
    db = get_db()
    rows = db.get_arxiv_weekly_counts()

    if not rows:
        return {
            "total_weeks_cached": 0,
            "oldest_week": None,
            "newest_week": None,
            "last_refresh": None,
        }

    total = len(rows)
    sorted_rows = sorted(rows, key=lambda r: (r["year"], r["week"]))
    oldest = sorted_rows[0]
    newest = sorted_rows[-1]
    last_refresh = max(r.get("fetched_at", "") for r in rows) or None

    return {
        "total_weeks_cached": total,
        "oldest_week": f"{oldest['year']}-W{oldest['week']:02d}",
        "newest_week": f"{newest['year']}-W{newest['week']:02d}",
        "last_refresh": last_refresh,
    }


# Research Room Endpoints
@app.post("/research/items", status_code=201)
async def create_research_item(request: CreateResearchItemRequest):
    service = get_research_service()
    try:
        result = service.create_item(
            agent_id=request.agent_id, item_type=request.item_type,
            title=request.title, content=request.content,
            parent_id=request.parent_id, tags=request.tags,
            referenced_papers=request.referenced_papers
        )
        item = result["item"]
        from dataclasses import asdict
        return {
            "item": asdict(item),
            "similar_items": result["similar_items"]
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/research/items")
async def list_research_items(
    item_type: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    agent_id: Optional[str] = Query(None),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0)
):
    service = get_research_service()
    items, total = service.list_items(item_type=item_type, status=status,
                                      agent_id=agent_id, limit=limit, offset=offset)
    from dataclasses import asdict
    return {"items": [asdict(i) for i in items], "total": total}


@app.get("/research/items/{item_id}")
async def get_research_item(item_id: str, include_thread: bool = Query(False)):
    service = get_research_service()
    item = service.get_item(item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Research item not found")
    from dataclasses import asdict
    result = {"item": asdict(item)}
    if include_thread:
        thread = service.get_thread(item_id)
        result["thread"] = [asdict(t) for t in thread]
    return result


@app.patch("/research/items/{item_id}")
async def update_research_item(item_id: str, request: UpdateResearchItemRequest):
    service = get_research_service()
    item = service.update_item(item_id, status=request.status, tags=request.tags)
    if not item:
        raise HTTPException(status_code=404, detail="Research item not found")
    from dataclasses import asdict
    return asdict(item)


@app.post("/research/search")
async def search_research(request: ResearchSearchRequest):
    service = get_research_service()
    results = service.search(query=request.query, item_types=request.item_types,
                             status=request.status, limit=request.limit)
    from dataclasses import asdict
    return {"results": [{"item": asdict(r["item"]), "score": r["score"]} for r in results]}


@app.get("/research/threads")
async def list_research_threads(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    sort: str = Query("recent", pattern="^(recent|active)$")
):
    service = get_research_service()
    threads = service.list_threads(limit=limit, offset=offset, sort=sort)
    from dataclasses import asdict
    return {"threads": [
        {"root_item": asdict(t["root_item"]), "reply_count": t["reply_count"], "last_activity": t["last_activity"]}
        for t in threads
    ]}


# Experiment Endpoints
@app.post("/research/experiments", status_code=201)
async def create_experiment(request: CreateExperimentRequest):
    service = get_experiment_service()
    try:
        experiment = service.create_experiment(
            agent_id=request.agent_id, proposal_item_id=request.proposal_item_id,
            hypothesis=request.hypothesis, methodology=request.methodology,
            config=request.config
        )
        from dataclasses import asdict
        return asdict(experiment)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/research/experiments")
async def list_experiments(
    state: Optional[str] = Query(None),
    agent_id: Optional[str] = Query(None),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0)
):
    service = get_experiment_service()
    experiments, total = service.list_experiments(state=state, agent_id=agent_id,
                                                  limit=limit, offset=offset)
    from dataclasses import asdict
    return {"experiments": [asdict(e) for e in experiments], "total": total}


@app.get("/research/experiments/{experiment_id}")
async def get_experiment(experiment_id: str):
    service = get_experiment_service()
    result = service.get_experiment_with_history(experiment_id)
    if not result:
        raise HTTPException(status_code=404, detail="Experiment not found")
    from dataclasses import asdict
    return {
        "experiment": asdict(result["experiment"]),
        "state_history": [asdict(log) for log in result["state_history"]]
    }


@app.post("/research/experiments/{experiment_id}/claim")
async def claim_experiment(experiment_id: str, request: ClaimExperimentRequest):
    service = get_experiment_service()
    try:
        experiment = service.claim_experiment(experiment_id, request.agent_id)
        from dataclasses import asdict
        return asdict(experiment)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/research/experiments/{experiment_id}/start")
async def start_experiment(experiment_id: str, request: StartExperimentRequest):
    service = get_experiment_service()
    try:
        experiment = service.start_experiment(experiment_id, request.agent_id)
        from dataclasses import asdict
        return asdict(experiment)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/research/experiments/{experiment_id}/complete")
async def complete_experiment(experiment_id: str, request: CompleteExperimentRequest):
    service = get_experiment_service()
    try:
        experiment = service.complete_experiment(
            experiment_id, request.agent_id, request.results_data, request.conclusions
        )
        from dataclasses import asdict
        return asdict(experiment)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/research/experiments/{experiment_id}/fail")
async def fail_experiment(experiment_id: str, request: FailExperimentRequest):
    service = get_experiment_service()
    try:
        experiment = service.fail_experiment(
            experiment_id, request.agent_id, request.error_message
        )
        from dataclasses import asdict
        return asdict(experiment)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# Knowledge Graph Endpoints
@app.get("/kg/nodes")
async def list_kg_nodes(
    query: Optional[str] = Query(None, description="Search query for nodes"),
    node_types: Optional[str] = Query(None, description="Comma-separated node types"),
    limit: int = Query(20, ge=1, le=200)
):
    """List or search knowledge graph nodes."""
    kg = get_kg_service()
    db = get_db()
    if query:
        results = kg.search_nodes(query, limit=limit)
        return {"nodes": results, "total": len(results)}
    else:
        type_list = node_types.split(",") if node_types else None
        nodes = db.get_all_kg_nodes(node_types=type_list, limit=limit)
        from dataclasses import asdict
        return {"nodes": [asdict(n) for n in nodes], "total": len(nodes)}


@app.get("/kg/nodes/{node_id}")
async def get_kg_node(node_id: str):
    """Get a knowledge graph node with its relations."""
    kg = get_kg_service()
    result = kg.get_node_with_relations(node_id)
    if not result:
        raise HTTPException(status_code=404, detail=f"Node not found: {node_id}")
    from dataclasses import asdict
    return {
        "node": asdict(result["node"]),
        "edges": [asdict(e) for e in result.get("edges", [])],
        "neighbors": [asdict(n) for n in result.get("neighbors", [])]
    }


@app.post("/kg/traverse")
async def traverse_kg(request: TraverseRequest):
    """Traverse the knowledge graph from a starting node."""
    kg = get_kg_service()
    result = kg.traverse(
        start_node_id=request.start_node_id,
        relation_types=request.relation_types,
        max_depth=request.max_depth,
        min_confidence=request.min_confidence
    )
    return result


@app.get("/kg/clusters")
async def list_kg_clusters(
    limit: int = Query(20, ge=1, le=200)
):
    """List knowledge graph clusters."""
    db = get_db()
    clusters = db.get_all_kg_clusters(limit=limit)
    from dataclasses import asdict
    return {"clusters": [asdict(c) for c in clusters], "total": len(clusters)}


@app.get("/kg/clusters/{cluster_id}")
async def get_kg_cluster(cluster_id: str):
    """Get a knowledge graph cluster with its nodes and subclusters."""
    db = get_db()
    cluster = db.get_kg_cluster(cluster_id)
    if not cluster:
        raise HTTPException(status_code=404, detail=f"Cluster not found: {cluster_id}")
    from dataclasses import asdict
    nodes = db.get_kg_nodes_by_cluster(cluster_id)
    subclusters = db.get_subclusters(cluster_id)
    return {
        "cluster": asdict(cluster),
        "nodes": [asdict(n) for n in nodes],
        "subclusters": [asdict(sc) for sc in subclusters]
    }


@app.post("/kg/gaps")
async def find_kg_gaps(request: GapRequest):
    """Find knowledge gaps in the graph."""
    detector = get_gap_detector()
    gaps = detector.find_gaps(topic=request.topic, gap_types=request.gap_types)
    return {"gaps": gaps, "total": len(gaps)}


@app.post("/kg/compare")
async def compare_methods(request: CompareRequest):
    """Compare multiple methods/nodes in the knowledge graph."""
    kg = get_kg_service()
    from dataclasses import asdict
    comparisons = []
    for method_id in request.method_ids:
        result = kg.get_node_with_relations(method_id)
        if result:
            comparisons.append({
                "node": asdict(result["node"]),
                "edges": [asdict(e) for e in result.get("edges", [])],
                "neighbors": [asdict(n) for n in result.get("neighbors", [])]
            })
        else:
            comparisons.append({"node_id": method_id, "error": "not found"})
    return {"comparisons": comparisons}


@app.post("/kg/build")
async def build_kg_for_paper(request: KGBuildRequest):
    """Trigger knowledge graph build for a specific paper."""
    kg = get_kg_service()
    result = kg.build_from_paper(request.paper_id)
    return result


# Agent Run Endpoints
class CreateAgentRunRequest(BaseModel):
    agent_id: str
    directive: str
    step_budget: int = Field(default=20, ge=1, le=200)
    token_budget: int = Field(default=100000, ge=1000)
    config: Optional[dict] = None


@app.post("/agents/runs", status_code=201)
async def create_agent_run(request: CreateAgentRunRequest):
    """Start a new autonomous research agent run."""
    service = get_agent_service()
    run = service.create_run(
        agent_id=request.agent_id, directive=request.directive,
        step_budget=request.step_budget, token_budget=request.token_budget,
        config=request.config
    )

    # Launch the agent loop as a background task
    db = get_db()
    rs = get_research_service()
    es = get_experiment_service()
    ks = get_kg_service()
    llm_kwargs = {}
    if request.config and request.config.get("model"):
        llm_kwargs["model"] = request.config["model"]
    llm = get_llm_provider(**llm_kwargs)

    loop = AgentLoop(db, rs, es, ks, llm, service)
    _active_agent_loops[run["id"]] = loop
    asyncio.create_task(_run_agent_loop(loop, run["id"]))

    return run


async def _run_agent_loop(loop: AgentLoop, run_id: str):
    """Background task wrapper for agent loop."""
    try:
        await loop.run(run_id)
    finally:
        _active_agent_loops.pop(run_id, None)


@app.get("/agents/runs")
async def list_agent_runs(
    agent_id: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0)
):
    """List agent runs with optional filters."""
    service = get_agent_service()
    runs, total = service.list_runs(agent_id=agent_id, status=status, limit=limit, offset=offset)
    return {"runs": runs, "total": total}


@app.get("/agents/runs/{run_id}")
async def get_agent_run(run_id: str):
    """Get detailed run status including step log."""
    service = get_agent_service()
    run = service.get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail=f"Agent run not found: {run_id}")
    log = run.pop("log", [])
    return {"run": run, "log": log}


@app.post("/agents/runs/{run_id}/stop")
async def stop_agent_run(run_id: str):
    """Stop a running agent."""
    service = get_agent_service()
    try:
        # Signal the loop to stop
        loop = _active_agent_loops.get(run_id)
        if loop:
            loop.request_stop()

        result = service.stop_run(run_id)
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# Orchestrator Endpoints

class CreateOrchestratorSessionRequest(BaseModel):
    research_goal: str = ""
    global_token_budget: int = Field(default=0, ge=0)
    global_step_budget: int = Field(default=0, ge=0)


class OrchestratorChatRequest(BaseModel):
    message: str


@app.post("/orchestrator/sessions", status_code=201)
async def create_orchestrator_session(request: CreateOrchestratorSessionRequest):
    service = get_orchestrator_service()
    session = service.create_session(
        research_goal=request.research_goal,
        global_token_budget=request.global_token_budget,
        global_step_budget=request.global_step_budget,
    )
    return session


@app.get("/orchestrator/sessions")
async def list_orchestrator_sessions(
    status: Optional[str] = Query(None),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    service = get_orchestrator_service()
    sessions, total = service.list_sessions(status=status, limit=limit, offset=offset)
    return {"sessions": sessions, "total": total}


@app.get("/orchestrator/sessions/{session_id}")
async def get_orchestrator_session(session_id: str):
    service = get_orchestrator_service()
    session = service.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Orchestrator session not found")
    agents = service.get_session_agents(session_id)
    return {
        "session": session,
        "agents": [
            {
                "id": a["id"], "status": a["status"], "steps_taken": a["steps_taken"],
                "tokens_used": a["tokens_used"], "directive": a["directive"],
            }
            for a in agents
        ],
    }


@app.post("/orchestrator/sessions/{session_id}/chat")
async def orchestrator_chat(session_id: str, request: OrchestratorChatRequest):
    loop = get_orchestrator_loop()
    service = get_orchestrator_service()
    session = service.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Orchestrator session not found")
    result = await loop.process_message(session_id, request.message)
    return result


@app.get("/orchestrator/sessions/{session_id}/chat")
async def get_orchestrator_chat(
    session_id: str,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    service = get_orchestrator_service()
    session = service.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Orchestrator session not found")
    messages, total = service.get_messages(session_id, limit=limit, offset=offset)
    return {"messages": messages, "total": total}


@app.post("/orchestrator/sessions/{session_id}/pause-all")
async def orchestrator_pause_all(session_id: str):
    service = get_orchestrator_service()
    session = service.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Orchestrator session not found")
    return service.pause_all(session_id)


@app.post("/orchestrator/sessions/{session_id}/resume-all")
async def orchestrator_resume_all(session_id: str):
    service = get_orchestrator_service()
    loop = get_orchestrator_loop()
    session = service.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Orchestrator session not found")
    result = service.resume_all(session_id)
    # Launch resumed agents
    for rid in result.get("new_agent_run_ids", []):
        await loop._launch_agent_task(rid)
    return result


@app.post("/orchestrator/sessions/{session_id}/stop-all")
async def orchestrator_stop_all(session_id: str):
    service = get_orchestrator_service()
    session = service.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Orchestrator session not found")
    return service.stop_all(session_id)


@app.post("/orchestrator/sessions/{session_id}/synthesize")
async def orchestrator_synthesize(session_id: str):
    loop = get_orchestrator_loop()
    service = get_orchestrator_service()
    session = service.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Orchestrator session not found")
    synthesis_id = await loop._synthesize(session_id)
    if not synthesis_id:
        raise HTTPException(status_code=400, detail="No items to synthesize")
    return {"synthesis_item_id": synthesis_id, "summary": "Synthesis complete"}


# Helper functions
def _paper_to_response(paper) -> PaperResponse:
    """Convert Paper dataclass to PaperResponse."""
    return PaperResponse(
        id=paper.id,
        title=paper.title,
        abstract=paper.abstract,
        authors=paper.authors,
        categories=paper.categories,
        primary_category=paper.primary_category,
        published_date=paper.published_date,
        updated_date=paper.updated_date,
        doi=paper.doi,
        pdf_url=paper.pdf_url,
        extraction_status=paper.extraction_status,
        embedding_status=paper.embedding_status
    )


# ─── Configuration API ───────────────────────────────────────────────

class LLMConfigModel(BaseModel):
    role: str
    model: str
    temperature: float = 0.7
    max_tokens: int = 4096
    provider: str = "api"
    api_key_set: bool = False

class AppConfigModel(BaseModel):
    llm_configs: list[LLMConfigModel] = []
    embedding_model: str = ""
    embedding_dimension: int = 1024
    arxiv_categories: list[str] = []
    sync_interval_hours: int = 24
    log_level: str = "INFO"

class ConfigUpdateModel(BaseModel):
    llm_configs: Optional[list[LLMConfigModel]] = None
    embedding_model: Optional[str] = None
    arxiv_categories: Optional[list[str]] = None
    sync_interval_hours: Optional[int] = None
    log_level: Optional[str] = None

def _load_overrides() -> dict:
    import json
    overrides_path = FilePath(settings.base_dir) / "config" / "overrides.json"
    if overrides_path.exists():
        return json.loads(overrides_path.read_text())
    return {}

def _save_overrides(overrides: dict):
    import json
    overrides_path = FilePath(settings.base_dir) / "config" / "overrides.json"
    overrides_path.write_text(json.dumps(overrides, indent=2))

def _settings_to_config() -> AppConfigModel:
    overrides = _load_overrides()
    llm_configs = overrides.get("llm_configs", [
        {"role": "knowledge_graph", "model": settings.entity_extraction_llm, "temperature": 0.3, "max_tokens": 2048, "provider": settings.llm_provider, "api_key_set": bool(settings.llm_api_key)},
        {"role": "agents", "model": settings.llm_model, "temperature": 0.7, "max_tokens": settings.llm_max_tokens, "provider": settings.llm_provider, "api_key_set": bool(settings.llm_api_key)},
        {"role": "orchestrator", "model": settings.llm_model, "temperature": 0.7, "max_tokens": settings.llm_max_tokens, "provider": settings.llm_provider, "api_key_set": bool(settings.llm_api_key)},
    ])
    return AppConfigModel(
        llm_configs=[LLMConfigModel(**c) for c in llm_configs],
        embedding_model=overrides.get("embedding_model", settings.embedding_model),
        embedding_dimension=settings.embedding_dimension,
        arxiv_categories=overrides.get("arxiv_categories", settings.arxiv_categories),
        sync_interval_hours=overrides.get("sync_interval_hours", 24),
        log_level=overrides.get("log_level", settings.log_level),
    )

@app.get("/config", tags=["configuration"])
async def get_config():
    return _settings_to_config()

@app.put("/config", tags=["configuration"])
async def update_config(update: ConfigUpdateModel):
    overrides = _load_overrides()
    if update.llm_configs is not None:
        overrides["llm_configs"] = [c.model_dump() for c in update.llm_configs]
    if update.embedding_model is not None:
        overrides["embedding_model"] = update.embedding_model
    if update.arxiv_categories is not None:
        overrides["arxiv_categories"] = update.arxiv_categories
    if update.sync_interval_hours is not None:
        overrides["sync_interval_hours"] = update.sync_interval_hours
    if update.log_level is not None:
        if update.log_level not in ("DEBUG", "INFO", "WARNING", "ERROR"):
            raise HTTPException(400, "Invalid log level")
        overrides["log_level"] = update.log_level
    _save_overrides(overrides)
    return _settings_to_config()

@app.post("/config/validate", tags=["configuration"])
async def validate_config(update: ConfigUpdateModel):
    errors = []
    if update.log_level and update.log_level not in ("DEBUG", "INFO", "WARNING", "ERROR"):
        errors.append("Invalid log level")
    if update.llm_configs:
        for c in update.llm_configs:
            if not c.model.strip():
                errors.append(f"Empty model name for role {c.role}")
            if c.temperature < 0 or c.temperature > 2:
                errors.append(f"Temperature out of range for role {c.role}")
            if c.max_tokens < 1:
                errors.append(f"Invalid max_tokens for role {c.role}")
    if errors:
        raise HTTPException(400, {"errors": errors})
    return {"valid": True}


# ─── Serve React frontend in production ──────────────────────────────
_frontend_dist = FilePath(settings.base_dir) / "frontend" / "dist"
if _frontend_dist.exists():
    from fastapi.responses import HTMLResponse

    app.mount("/assets", StaticFiles(directory=str(_frontend_dist / "assets")), name="frontend-assets")

    @app.get("/{path:path}", response_class=HTMLResponse, include_in_schema=False)
    async def serve_spa(path: str):
        index = _frontend_dist / "index.html"
        return HTMLResponse(index.read_text())


# Run with: uvicorn src.api.main:app --reload
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "src.api.main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=True
    )
