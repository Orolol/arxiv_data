"""UI routes for the Pilot UI (Phase 6)."""
import asyncio
from typing import Optional
from fastapi import APIRouter, Request, Form, Query, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from dataclasses import asdict

from config.settings import settings
from src.storage.database import Database
from src.embedders.embedder import Embedder
from src.storage.vector_store import VectorStore
from src.services.research_service import ResearchService
from src.services.experiment_service import ExperimentService
from src.services.pipeline_service import PipelineService
from src.services.kg_service import KGService
from src.services.gap_detector import GapDetector
from src.services.agent_service import AgentService
from src.services.orchestrator_service import OrchestratorService
from src.services.orchestrator_loop import OrchestratorLoop
from src.services.llm_provider import get_llm_provider
from src.models.kg_models import NodeType

router = APIRouter(prefix="/ui", tags=["ui"])
templates = Jinja2Templates(directory=str(settings.template_dir))


class ChatConnectionManager:
    """Manages WebSocket connections per orchestrator session."""

    def __init__(self):
        self.connections: dict[str, list[WebSocket]] = {}

    async def connect(self, session_id: str, ws: WebSocket):
        await ws.accept()
        self.connections.setdefault(session_id, []).append(ws)

    def disconnect(self, session_id: str, ws: WebSocket):
        if session_id in self.connections:
            self.connections[session_id] = [c for c in self.connections[session_id] if c != ws]

    async def broadcast_html(self, session_id: str, html: str):
        for ws in self.connections.get(session_id, []):
            try:
                await ws.send_text(html)
            except Exception:
                pass


chat_ws_manager = ChatConnectionManager()

# Service accessors (reuse from main.py pattern)
_db: Optional[Database] = None
_embedder: Optional[Embedder] = None
_vector_store: Optional[VectorStore] = None
_research_service: Optional[ResearchService] = None
_experiment_service: Optional[ExperimentService] = None
_kg_service: Optional[KGService] = None
_gap_detector: Optional[GapDetector] = None
_agent_service: Optional[AgentService] = None
_orchestrator_service: Optional[OrchestratorService] = None
_orchestrator_loop: Optional[OrchestratorLoop] = None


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
        _kg_service = KGService(get_db())
    return _kg_service


def get_gap_detector() -> GapDetector:
    global _gap_detector
    if _gap_detector is None:
        _gap_detector = GapDetector(get_db())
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


# ─── Dashboard ────────────────────────────────────────────────────────────────

@router.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    """Dashboard with KB stats, recent activity, experiments, pipeline status."""
    try:
        db = get_db()
        stats = db.get_stats()
        total = stats["total_papers"]
        extracted = stats["by_extraction_status"].get("completed", 0)
        embedded = stats["by_embedding_status"].get("completed", 0)

        # Recent activity
        activity = db.get_activity_log(limit=10)

        # Research threads (recent)
        research_svc = get_research_service()
        threads = research_svc.list_threads(limit=10, sort="recent")

        # Experiments summary
        exp_svc = get_experiment_service()
        experiments, exp_total = exp_svc.list_experiments(limit=10)

        # Active pipelines
        active_pipelines = []
        for pid, state in PipelineService._active_pipelines.items():
            active_pipelines.append(asdict(state))

        # KG stats
        try:
            kg_stats = db.get_kg_stats()
        except Exception:
            kg_stats = {"total_nodes": 0, "total_edges": 0, "total_clusters": 0}

        context = {
            "request": request,
            "stats": {
                "total_papers": total,
                "total_chunks": stats["total_chunks"],
                "total_enriched_chunks": stats.get("total_enriched_chunks", 0),
                "extracted": extracted,
                "embedded": embedded,
                "extraction_pct": round(extracted / total * 100, 1) if total > 0 else 0,
                "embedding_pct": round(embedded / total * 100, 1) if total > 0 else 0,
                "by_category": stats.get("by_category", {}),
                "kg_nodes": kg_stats.get("total_nodes", 0),
                "kg_edges": kg_stats.get("total_edges", 0),
                "kg_clusters": kg_stats.get("total_clusters", 0),
            },
            "activity": activity,
            "threads": threads,
            "experiments": [asdict(e) for e in experiments],
            "exp_total": exp_total,
            "active_pipelines": active_pipelines,
        }
        return templates.TemplateResponse("dashboard.html", context)
    except Exception as e:
        return templates.TemplateResponse("dashboard.html", {
            "request": request,
            "stats": {"total_papers": 0, "total_chunks": 0, "total_enriched_chunks": 0,
                       "extracted": 0, "embedded": 0, "extraction_pct": 0, "embedding_pct": 0,
                       "by_category": {}},
            "activity": [],
            "threads": [],
            "experiments": [],
            "exp_total": 0,
            "active_pipelines": [],
            "error": str(e),
        })


# ─── Knowledge Base ───────────────────────────────────────────────────────────

@router.get("/kb/search", response_class=HTMLResponse)
async def kb_search(
    request: Request,
    query: Optional[str] = None,
    categories: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    techniques: Optional[str] = None,
    models: Optional[str] = None,
    benchmarks: Optional[str] = None,
    limit: int = 20,
):
    """Knowledge base search page with filters."""
    results = []
    completeness = None
    error = None

    if query:
        try:
            db = get_db()
            embedder = get_embedder()
            vs = get_vector_store()

            cat_list = [c.strip() for c in categories.split(",") if c.strip()] if categories else None
            tech_list = [t.strip() for t in techniques.split(",") if t.strip()] if techniques else None
            model_list = [m.strip() for m in models.split(",") if m.strip()] if models else None
            bench_list = [b.strip() for b in benchmarks.split(",") if b.strip()] if benchmarks else None

            use_enriched = any([model_list, bench_list, tech_list])

            if use_enriched:
                query_embedding = embedder.embed_query(query)
                results = vs.search_enriched(
                    query_embedding=query_embedding,
                    limit=limit,
                    models=model_list,
                    benchmarks=bench_list,
                    techniques=tech_list,
                    categories=cat_list,
                    date_from=date_from if date_from else None,
                    date_to=date_to if date_to else None,
                )
            else:
                raw = embedder.search(
                    query=query,
                    limit=limit,
                    categories=cat_list,
                    date_from=date_from if date_from else None,
                    date_to=date_to if date_to else None,
                )
                results = raw

            stats = db.get_stats()
            total = stats["total_papers"]
            extracted = stats["by_extraction_status"].get("completed", 0)
            embedded = stats["by_embedding_status"].get("completed", 0)
            completeness = {
                "total_papers": total,
                "extracted_papers": extracted,
                "embedded_papers": embedded,
                "extraction_pct": round(extracted / total * 100, 1) if total > 0 else 0,
                "embedding_pct": round(embedded / total * 100, 1) if total > 0 else 0,
            }
        except Exception as e:
            error = str(e)

    context = {
        "request": request,
        "query": query or "",
        "categories": categories or "",
        "date_from": date_from or "",
        "date_to": date_to or "",
        "techniques": techniques or "",
        "models": models or "",
        "benchmarks": benchmarks or "",
        "limit": limit,
        "results": results,
        "completeness": completeness,
        "error": error,
    }
    return templates.TemplateResponse("kb/search.html", context)


@router.get("/kb/paper/{paper_id}", response_class=HTMLResponse)
async def kb_paper_detail(request: Request, paper_id: str):
    """Paper detail view with metadata, chunks, entities."""
    try:
        db = get_db()
        paper = db.get_paper(paper_id)
        if not paper:
            raise HTTPException(status_code=404, detail="Paper not found")

        # Get chunks (legacy)
        chunks = db.get_chunks_by_paper(paper_id)

        # Get enriched chunks (v2)
        enriched_chunks = []
        try:
            enriched_chunks = db.get_enriched_chunks_by_paper(paper_id)
        except Exception:
            pass

        # Get KG nodes for this paper
        kg_nodes = []
        try:
            kg_nodes = db.get_kg_nodes_by_paper(paper_id)
        except Exception:
            pass

        context = {
            "request": request,
            "paper": asdict(paper),
            "chunks": [{"chunk_index": c.chunk_index, "chunk_type": c.chunk_type,
                         "content": c.content, "token_count": c.token_count} for c in chunks],
            "enriched_chunks": [asdict(ec) for ec in enriched_chunks],
            "kg_nodes": kg_nodes,
        }
        return templates.TemplateResponse("kb/paper.html", context)
    except HTTPException:
        raise
    except Exception as e:
        return templates.TemplateResponse("kb/paper.html", {
            "request": request,
            "paper": None,
            "chunks": [],
            "enriched_chunks": [],
            "kg_nodes": [],
            "error": str(e),
        })


# ─── Research Room ────────────────────────────────────────────────────────────

@router.get("/research/threads", response_class=HTMLResponse)
async def research_threads(
    request: Request,
    sort: str = "recent",
    limit: int = 20,
    offset: int = 0,
):
    """List research threads."""
    try:
        svc = get_research_service()
        threads = svc.list_threads(limit=limit, offset=offset, sort=sort)
        context = {
            "request": request,
            "threads": threads,
            "sort": sort,
            "limit": limit,
            "offset": offset,
        }
        return templates.TemplateResponse("research/threads.html", context)
    except Exception as e:
        return templates.TemplateResponse("research/threads.html", {
            "request": request,
            "threads": [],
            "sort": sort,
            "limit": limit,
            "offset": offset,
            "error": str(e),
        })


@router.get("/research/threads/{item_id}", response_class=HTMLResponse)
async def research_thread_detail(request: Request, item_id: str):
    """Thread detail with indented replies."""
    try:
        svc = get_research_service()
        root_item = svc.get_item(item_id)
        if not root_item:
            raise HTTPException(status_code=404, detail="Thread not found")

        thread_items = svc.get_thread(item_id)

        context = {
            "request": request,
            "root_item": asdict(root_item),
            "thread_items": [asdict(t) for t in thread_items],
        }
        return templates.TemplateResponse("research/thread.html", context)
    except HTTPException:
        raise
    except Exception as e:
        return templates.TemplateResponse("research/thread.html", {
            "request": request,
            "root_item": None,
            "thread_items": [],
            "error": str(e),
        })


@router.get("/research/new", response_class=HTMLResponse)
async def research_new_form(request: Request):
    """Form to create a new research directive."""
    return templates.TemplateResponse("research/new.html", {
        "request": request,
        "error": None,
        "success": None,
    })


@router.post("/research/new", response_class=HTMLResponse)
async def research_new_submit(
    request: Request,
    title: str = Form(...),
    content: str = Form(...),
    tags: str = Form(""),
    referenced_papers: str = Form(""),
):
    """Create a new research directive."""
    try:
        svc = get_research_service()
        tag_list = [t.strip() for t in tags.split(",") if t.strip()]
        paper_list = [p.strip() for p in referenced_papers.split(",") if p.strip()]

        result = svc.create_item(
            agent_id="ui_user",
            item_type="directive",
            title=title,
            content=content,
            tags=tag_list if tag_list else None,
            referenced_papers=paper_list if paper_list else None,
        )
        item = result["item"]
        return RedirectResponse(url=f"/ui/research/threads/{item.id}", status_code=303)
    except Exception as e:
        return templates.TemplateResponse("research/new.html", {
            "request": request,
            "error": str(e),
            "success": None,
            "title": title,
            "content": content,
            "tags": tags,
            "referenced_papers": referenced_papers,
        })


@router.post("/research/threads/{item_id}/reply", response_class=HTMLResponse)
async def research_reply(
    request: Request,
    item_id: str,
    content: str = Form(...),
    item_type: str = Form("idea"),
    title: str = Form(""),
):
    """Reply to a thread."""
    try:
        svc = get_research_service()
        if not title:
            title = f"Re: {item_type}"

        svc.create_item(
            agent_id="ui_user",
            item_type=item_type,
            title=title,
            content=content,
            parent_id=item_id,
        )
        return RedirectResponse(url=f"/ui/research/threads/{item_id}", status_code=303)
    except Exception as e:
        # Re-render thread with error
        root_item = svc.get_item(item_id)
        thread_items = svc.get_thread(item_id) if root_item else []
        return templates.TemplateResponse("research/thread.html", {
            "request": request,
            "root_item": asdict(root_item) if root_item else None,
            "thread_items": [asdict(t) for t in thread_items],
            "error": str(e),
        })


# ─── Experiments ──────────────────────────────────────────────────────────────

@router.get("/experiments", response_class=HTMLResponse)
async def experiments_list(
    request: Request,
    state: Optional[str] = None,
    limit: int = 20,
    offset: int = 0,
):
    """Experiments list with state filter."""
    try:
        svc = get_experiment_service()
        experiments, total = svc.list_experiments(state=state, limit=limit, offset=offset)
        context = {
            "request": request,
            "experiments": [asdict(e) for e in experiments],
            "total": total,
            "state_filter": state or "",
            "limit": limit,
            "offset": offset,
        }
        return templates.TemplateResponse("experiments/list.html", context)
    except Exception as e:
        return templates.TemplateResponse("experiments/list.html", {
            "request": request,
            "experiments": [],
            "total": 0,
            "state_filter": state or "",
            "limit": limit,
            "offset": offset,
            "error": str(e),
        })


@router.get("/experiments/{experiment_id}", response_class=HTMLResponse)
async def experiment_detail(request: Request, experiment_id: str):
    """Experiment detail with state history."""
    try:
        svc = get_experiment_service()
        result = svc.get_experiment_with_history(experiment_id)
        if not result:
            raise HTTPException(status_code=404, detail="Experiment not found")

        context = {
            "request": request,
            "experiment": asdict(result["experiment"]),
            "state_history": [asdict(log) for log in result["state_history"]],
        }
        return templates.TemplateResponse("experiments/detail.html", context)
    except HTTPException:
        raise
    except Exception as e:
        return templates.TemplateResponse("experiments/detail.html", {
            "request": request,
            "experiment": None,
            "state_history": [],
            "error": str(e),
        })


# ─── Pipeline ─────────────────────────────────────────────────────────────────

@router.get("/pipeline", response_class=HTMLResponse)
async def pipeline_status(request: Request):
    """Pipeline control panel with status and history."""
    try:
        db = get_db()

        # Active pipelines
        active_pipelines = []
        for pid, state in PipelineService._active_pipelines.items():
            active_pipelines.append(asdict(state))

        # Operation history from activity log
        history = db.get_activity_log(event_type="pipeline_event", limit=30)

        context = {
            "request": request,
            "active_pipelines": active_pipelines,
            "history": history,
        }
        return templates.TemplateResponse("pipeline/status.html", context)
    except Exception as e:
        return templates.TemplateResponse("pipeline/status.html", {
            "request": request,
            "active_pipelines": [],
            "history": [],
            "error": str(e),
        })


@router.post("/pipeline/trigger", response_class=HTMLResponse)
async def pipeline_trigger(
    request: Request,
    operations: str = Form("sync,extract,embed"),
    sync_days: int = Form(7),
    extract_limit: int = Form(100),
    embed_limit: int = Form(100),
):
    """Trigger a pipeline run."""
    try:
        db = get_db()
        op_list = [op.strip() for op in operations.split(",") if op.strip()]

        service = PipelineService(db)
        pipeline_id = service.pipeline_id

        # Run in background
        loop = asyncio.get_event_loop()
        loop.run_in_executor(
            None,
            service.run,
            op_list,
            sync_days,
            extract_limit,
            embed_limit,
        )

        return RedirectResponse(url="/ui/pipeline", status_code=303)
    except Exception as e:
        return templates.TemplateResponse("pipeline/status.html", {
            "request": request,
            "active_pipelines": [],
            "history": [],
            "error": str(e),
        })


# ─── Knowledge Graph ──────────────────────────────────────────────────────────

@router.get("/kg/nodes", response_class=HTMLResponse)
async def kg_nodes(
    request: Request,
    query: Optional[str] = None,
    node_type: Optional[str] = None,
    limit: int = 50,
):
    """Browse and search KG nodes."""
    try:
        db = get_db()
        node_types_list = [t.value for t in NodeType]

        if query:
            # Use FTS search
            nodes = db.search_kg_nodes_fts(query, limit=limit)
            # Filter by type if specified
            if node_type:
                nodes = [n for n in nodes if n.node_type == node_type]
        elif node_type:
            nodes = db.get_kg_nodes_by_type(node_type, limit=limit)
        else:
            nodes = db.get_all_kg_nodes(limit=limit)

        context = {
            "request": request,
            "nodes": nodes,
            "query": query or "",
            "node_type": node_type or "",
            "node_types": node_types_list,
            "limit": limit,
        }
        return templates.TemplateResponse("kg/nodes.html", context)
    except Exception as e:
        return templates.TemplateResponse("kg/nodes.html", {
            "request": request,
            "nodes": [],
            "query": query or "",
            "node_type": node_type or "",
            "node_types": [t.value for t in NodeType],
            "limit": limit,
            "error": str(e),
        })


@router.get("/kg/nodes/{node_id}", response_class=HTMLResponse)
async def kg_node_detail(request: Request, node_id: str):
    """Node detail with relationships."""
    try:
        db = get_db()
        node = db.get_kg_node(node_id)
        if not node:
            raise HTTPException(status_code=404, detail="Node not found")

        edges = db.get_edges_for_node(node_id)
        # Build neighbors map
        neighbor_ids = set()
        for e in edges:
            if e.source_node_id != node_id:
                neighbor_ids.add(e.source_node_id)
            if e.target_node_id != node_id:
                neighbor_ids.add(e.target_node_id)

        neighbors_map = {}
        for nid in neighbor_ids:
            n = db.get_kg_node(nid)
            if n:
                neighbors_map[nid] = n

        context = {
            "request": request,
            "node": node,
            "edges": edges,
            "neighbors_map": neighbors_map,
        }
        return templates.TemplateResponse("kg/node.html", context)
    except HTTPException:
        raise
    except Exception as e:
        return templates.TemplateResponse("kg/node.html", {
            "request": request,
            "node": None,
            "edges": [],
            "neighbors_map": {},
            "error": str(e),
        })


@router.get("/kg/clusters", response_class=HTMLResponse)
async def kg_clusters(request: Request):
    """Browse KG clusters."""
    try:
        db = get_db()
        clusters = db.get_all_kg_clusters()
        context = {
            "request": request,
            "clusters": clusters,
        }
        return templates.TemplateResponse("kg/clusters.html", context)
    except Exception as e:
        return templates.TemplateResponse("kg/clusters.html", {
            "request": request,
            "clusters": [],
            "error": str(e),
        })


@router.get("/kg/clusters/{cluster_id}", response_class=HTMLResponse)
async def kg_cluster_detail(request: Request, cluster_id: str):
    """Cluster detail with member nodes and sub-clusters."""
    try:
        db = get_db()
        cluster = db.get_kg_cluster(cluster_id)
        if not cluster:
            raise HTTPException(status_code=404, detail="Cluster not found")

        nodes = db.get_kg_nodes_by_cluster(cluster_id)
        subclusters = db.get_subclusters(cluster_id)

        context = {
            "request": request,
            "cluster": cluster,
            "nodes": nodes,
            "subclusters": subclusters,
        }
        return templates.TemplateResponse("kg/cluster.html", context)
    except HTTPException:
        raise
    except Exception as e:
        return templates.TemplateResponse("kg/cluster.html", {
            "request": request,
            "cluster": None,
            "nodes": [],
            "subclusters": [],
            "error": str(e),
        })


@router.get("/kg/gaps", response_class=HTMLResponse)
async def kg_gaps(
    request: Request,
    topic: Optional[str] = None,
    gap_types: Optional[list[str]] = Query(None),
):
    """Research gap finder."""
    gaps = None
    selected_types = gap_types or ["combination", "scaling", "contradiction", "stale_direction"]
    error = None

    if topic is not None:
        try:
            detector = get_gap_detector()
            gaps = detector.find_gaps(topic=topic if topic else None, gap_types=gap_types)
        except Exception as e:
            error = str(e)
            gaps = []

    context = {
        "request": request,
        "topic": topic or "",
        "selected_types": selected_types,
        "gaps": gaps,
        "error": error,
    }
    return templates.TemplateResponse("kg/gaps.html", context)


# ─── Agent Runs ──────────────────────────────────────────────────────────────

@router.get("/agents/runs", response_class=HTMLResponse)
async def agent_runs_list(
    request: Request,
    status: Optional[str] = None,
    agent_id: Optional[str] = None,
    limit: int = 20,
    offset: int = 0,
):
    """List agent runs with status filter."""
    try:
        svc = get_agent_service()
        runs, total = svc.list_runs(agent_id=agent_id, status=status, limit=limit, offset=offset)
        context = {
            "request": request,
            "runs": runs,
            "total": total,
            "status_filter": status or "",
            "limit": limit,
            "offset": offset,
        }
        return templates.TemplateResponse("agents/runs.html", context)
    except Exception as e:
        return templates.TemplateResponse("agents/runs.html", {
            "request": request,
            "runs": [],
            "total": 0,
            "status_filter": status or "",
            "limit": limit,
            "offset": offset,
            "error": str(e),
        })


@router.get("/agents/runs/{run_id}", response_class=HTMLResponse)
async def agent_run_detail(request: Request, run_id: str):
    """Agent run detail with step log."""
    try:
        svc = get_agent_service()
        run = svc.get_run(run_id)
        if not run:
            raise HTTPException(status_code=404, detail="Agent run not found")

        context = {
            "request": request,
            "run": run,
            "log": run.get("log", []),
        }
        return templates.TemplateResponse("agents/run.html", context)
    except HTTPException:
        raise
    except Exception as e:
        return templates.TemplateResponse("agents/run.html", {
            "request": request,
            "run": None,
            "log": [],
            "error": str(e),
        })


@router.get("/agents/new", response_class=HTMLResponse)
async def agent_new_form(request: Request):
    """Form to start a new agent run."""
    return templates.TemplateResponse("agents/new.html", {
        "request": request,
        "error": None,
        "success": None,
    })


@router.post("/agents/new", response_class=HTMLResponse)
async def agent_new_submit(
    request: Request,
    agent_id: str = Form(...),
    directive: str = Form(...),
    step_budget: int = Form(20),
    token_budget: int = Form(100000),
    model: str = Form(""),
):
    """Create and start a new agent run."""
    try:
        svc = get_agent_service()
        config = {}
        if model.strip():
            config["model"] = model.strip()

        agent_run = svc.create_run(
            agent_id=agent_id,
            directive=directive,
            step_budget=step_budget,
            token_budget=token_budget,
            config=config if config else None,
        )
        run_id = agent_run["id"]

        # Launch agent loop as background task
        from src.services.agent_loop import AgentLoop
        from src.services.kg_service import KGService
        from src.services.llm_provider import get_llm_provider

        db = get_db()
        rs = get_research_service()
        es = get_experiment_service()
        ks = get_kg_service()
        llm_kwargs = {}
        if model.strip():
            llm_kwargs["model"] = model.strip()
        llm = get_llm_provider(**llm_kwargs)

        loop = AgentLoop(db, rs, es, ks, llm, svc)
        asyncio.create_task(loop.run(run_id))

        return RedirectResponse(url=f"/ui/agents/runs/{run_id}", status_code=303)
    except Exception as e:
        return templates.TemplateResponse("agents/new.html", {
            "request": request,
            "error": str(e),
            "success": None,
            "agent_id": agent_id,
            "directive": directive,
            "step_budget": step_budget,
            "token_budget": token_budget,
            "model": model,
        })


@router.post("/agents/runs/{run_id}/stop", response_class=HTMLResponse)
async def agent_run_stop(request: Request, run_id: str):
    """Stop a running agent."""
    try:
        svc = get_agent_service()
        svc.stop_run(run_id)
        return RedirectResponse(url=f"/ui/agents/runs/{run_id}", status_code=303)
    except Exception:
        return RedirectResponse(url=f"/ui/agents/runs/{run_id}", status_code=303)


@router.post("/agents/runs/{run_id}/rerun", response_class=HTMLResponse)
async def agent_run_rerun(request: Request, run_id: str):
    """Rerun an agent with the same parameters."""
    try:
        svc = get_agent_service()
        old_run = svc.get_run(run_id)
        if not old_run:
            raise HTTPException(status_code=404, detail="Agent run not found")

        config = old_run.get("config") or {}
        model = config.get("model", "")

        new_run = svc.create_run(
            agent_id=old_run["agent_id"],
            directive=old_run["directive"],
            step_budget=old_run["step_budget"],
            token_budget=old_run["token_budget"],
            config=config if config else None,
        )
        new_run_id = new_run["id"]

        # Launch agent loop
        from src.services.agent_loop import AgentLoop
        from src.services.llm_provider import get_llm_provider

        db = get_db()
        rs = get_research_service()
        es = get_experiment_service()
        ks = get_kg_service()
        llm_kwargs = {}
        if model:
            llm_kwargs["model"] = model
        llm = get_llm_provider(**llm_kwargs)

        loop = AgentLoop(db, rs, es, ks, llm, svc)
        asyncio.create_task(loop.run(new_run_id))

        return RedirectResponse(url=f"/ui/agents/runs/{new_run_id}", status_code=303)
    except HTTPException:
        raise
    except Exception:
        return RedirectResponse(url=f"/ui/agents/runs/{run_id}", status_code=303)


# ─── HTMX partial endpoints for auto-refresh ─────────────────────────────────

@router.get("/partials/dashboard-stats", response_class=HTMLResponse)
async def partial_dashboard_stats(request: Request):
    """Partial: dashboard stats for HTMX refresh."""
    try:
        db = get_db()
        stats = db.get_stats()
        total = stats["total_papers"]
        extracted = stats["by_extraction_status"].get("completed", 0)
        embedded = stats["by_embedding_status"].get("completed", 0)
        try:
            kg_stats = db.get_kg_stats()
        except Exception:
            kg_stats = {"total_nodes": 0, "total_edges": 0, "total_clusters": 0}

        context = {
            "request": request,
            "stats": {
                "total_papers": total,
                "total_chunks": stats["total_chunks"],
                "total_enriched_chunks": stats.get("total_enriched_chunks", 0),
                "extracted": extracted,
                "embedded": embedded,
                "extraction_pct": round(extracted / total * 100, 1) if total > 0 else 0,
                "embedding_pct": round(embedded / total * 100, 1) if total > 0 else 0,
                "by_category": stats.get("by_category", {}),
                "kg_nodes": kg_stats.get("total_nodes", 0),
                "kg_edges": kg_stats.get("total_edges", 0),
                "kg_clusters": kg_stats.get("total_clusters", 0),
            },
        }
        return templates.TemplateResponse("partials/dashboard_stats.html", context)
    except Exception:
        return HTMLResponse("<p>Error loading stats</p>")


@router.get("/partials/pipeline-status", response_class=HTMLResponse)
async def partial_pipeline_status(request: Request):
    """Partial: pipeline status for HTMX polling."""
    try:
        active_pipelines = []
        for pid, state in PipelineService._active_pipelines.items():
            active_pipelines.append(asdict(state))
        context = {
            "request": request,
            "active_pipelines": active_pipelines,
        }
        return templates.TemplateResponse("partials/pipeline_active.html", context)
    except Exception:
        return HTMLResponse("<p>Error loading pipeline status</p>")


@router.get("/partials/agent-runs-table", response_class=HTMLResponse)
async def partial_agent_runs_table(
    request: Request,
    status: Optional[str] = None,
    limit: int = 20,
    offset: int = 0,
):
    """Partial: agent runs table for HTMX polling."""
    try:
        svc = get_agent_service()
        runs, total = svc.list_runs(status=status if status else None, limit=limit, offset=offset)
        context = {
            "request": request,
            "runs": runs,
            "total": total,
            "status_filter": status or "",
        }
        return templates.TemplateResponse("partials/agent_runs_table.html", context)
    except Exception:
        return HTMLResponse("<p>Error loading agent runs</p>")


@router.get("/partials/agent-run-detail/{run_id}", response_class=HTMLResponse)
async def partial_agent_run_detail(request: Request, run_id: str):
    """Partial: agent run detail for HTMX polling."""
    try:
        svc = get_agent_service()
        run = svc.get_run(run_id)
        if not run:
            return HTMLResponse("<p>Run not found</p>")
        context = {
            "request": request,
            "run": run,
            "log": run.get("log", []),
        }
        return templates.TemplateResponse("partials/agent_run_detail.html", context)
    except Exception:
        return HTMLResponse("<p>Error loading run detail</p>")


# ─── Orchestrator ─────────────────────────────────────────────────────────────

@router.get("/orchestrator", response_class=HTMLResponse)
async def orchestrator_main(request: Request):
    """Main orchestrator page — redirects to active session or creates new."""
    svc = get_orchestrator_service()
    session = svc.get_or_create_active_session()
    return RedirectResponse(url=f"/ui/orchestrator/sessions/{session['id']}", status_code=302)


@router.get("/orchestrator/sessions/{session_id}", response_class=HTMLResponse)
async def orchestrator_session(request: Request, session_id: str):
    """Orchestrator chat view for a specific session."""
    svc = get_orchestrator_service()
    session = svc.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    messages, total = svc.get_messages(session_id, limit=50)
    agents = svc.get_session_agents(session_id)
    context = {
        "request": request,
        "session": session,
        "messages": messages,
        "agents": agents,
        "nav_active": "orchestrator",
    }
    return templates.TemplateResponse("orchestrator/chat.html", context)


@router.post("/orchestrator/chat", response_class=HTMLResponse)
async def orchestrator_chat_post(request: Request, session_id: str = Form(...), message: str = Form(...)):
    """Send a chat message via HTMX form POST."""
    loop = get_orchestrator_loop()
    svc = get_orchestrator_service()
    session = svc.get_session(session_id)
    if not session:
        return HTMLResponse("<p>Session not found</p>")
    await loop.process_message(session_id, message)
    # Return updated chat partial and broadcast to WS clients
    messages, total = svc.get_messages(session_id, limit=50)
    context = {"request": request, "messages": messages, "session_id": session_id}
    html = templates.TemplateResponse("partials/orchestrator_chat.html", context).body.decode()
    await chat_ws_manager.broadcast_html(session_id, html)
    return HTMLResponse(html)


@router.get("/partials/orchestrator-chat/{session_id}", response_class=HTMLResponse)
async def partial_orchestrator_chat(request: Request, session_id: str):
    """HTMX partial: chat messages for polling."""
    svc = get_orchestrator_service()
    messages, total = svc.get_messages(session_id, limit=50)
    context = {"request": request, "messages": messages, "session_id": session_id}
    return templates.TemplateResponse("partials/orchestrator_chat.html", context)


@router.get("/partials/orchestrator-agents/{session_id}", response_class=HTMLResponse)
async def partial_orchestrator_agents(request: Request, session_id: str):
    """HTMX partial: agent status cards for polling."""
    svc = get_orchestrator_service()
    agents = svc.get_session_agents(session_id)
    session = svc.get_session(session_id)
    context = {"request": request, "agents": agents, "session": session, "session_id": session_id}
    return templates.TemplateResponse("partials/orchestrator_agents.html", context)


@router.websocket("/ws/orchestrator-chat/{session_id}")
async def ws_orchestrator_chat(websocket: WebSocket, session_id: str):
    """WebSocket: push chat updates to connected clients."""
    await chat_ws_manager.connect(session_id, websocket)
    svc = get_orchestrator_service()
    last_count = 0
    try:
        # Send initial state
        messages, total = svc.get_messages(session_id, limit=50)
        last_count = total
        # Keep alive and poll for new messages from background agents
        while True:
            try:
                # Wait for client pings or timeout to check for new messages
                await asyncio.wait_for(websocket.receive_text(), timeout=2.0)
            except asyncio.TimeoutError:
                pass
            # Check for new messages (from agent loops running in background)
            messages, total = svc.get_messages(session_id, limit=50)
            if total != last_count:
                last_count = total
                # Render and push
                html = templates.get_template("partials/orchestrator_chat.html").render(
                    messages=messages, session_id=session_id
                )
                await websocket.send_text(html)
    except WebSocketDisconnect:
        pass
    finally:
        chat_ws_manager.disconnect(session_id, websocket)
