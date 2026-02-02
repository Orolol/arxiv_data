import sqlite3
import json
from pathlib import Path
from datetime import datetime
from typing import Optional
from dataclasses import dataclass, field, asdict
from contextlib import contextmanager

from config.settings import settings


@dataclass
class Paper:
    """Paper metadata model."""
    id: str  # arXiv ID (e.g., "2401.12345")
    title: str
    abstract: str
    authors: list[str]
    categories: list[str]
    primary_category: str
    published_date: str
    updated_date: str
    doi: Optional[str] = None
    journal_ref: Optional[str] = None
    pdf_url: Optional[str] = None
    pdf_path: Optional[str] = None
    markdown_path: Optional[str] = None
    extraction_status: str = "pending"
    embedding_status: str = "pending"
    version: int = 1
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


@dataclass
class Chunk:
    """Text chunk for RAG (legacy v1)."""
    id: Optional[int] = None
    paper_id: str = ""
    chunk_index: int = 0
    chunk_type: str = ""  # 'abstract', 'introduction', 'method', etc.
    content: str = ""
    token_count: int = 0
    embedding_id: Optional[str] = None


@dataclass
class EnrichedChunk:
    """
    Enriched text chunk with entity metadata (v2).

    Supports hierarchical chunking with three levels:
    - summary: Paper-level summary (1 per paper)
    - section: Section-level chunks (semantic boundaries)
    - atomic: Atomic facts/propositions (fine-grained)
    """
    id: Optional[str] = None  # "{paper_id}_{chunk_level}_{index}"
    paper_id: str = ""
    chunk_level: str = ""  # 'summary', 'section', 'atomic'
    section_type: str = ""  # 'abstract', 'introduction', 'methodology', etc.
    content: str = ""
    token_count: int = 0

    # Extracted entities (stored as JSON in DB)
    techniques: list[str] = field(default_factory=list)
    models_mentioned: list[str] = field(default_factory=list)
    benchmarks: list[str] = field(default_factory=list)
    metrics: dict[str, float] = field(default_factory=dict)

    # Importance classification
    contribution_type: str = "citation"  # 'core', 'comparison', 'baseline', 'citation'
    is_key_result: bool = False

    # Embedding status
    embedding_status: str = "pending"
    embedding_id: Optional[str] = None

    # Timestamps
    created_at: Optional[str] = None
    updated_at: Optional[str] = None

    def generate_id(self, index: int = 0) -> str:
        """Generate a unique chunk ID."""
        return f"{self.paper_id}_{self.chunk_level}_{index}"


@dataclass
class SyncState:
    """Synchronization state tracking."""
    id: int = 1
    last_sync_date: Optional[str] = None
    last_paper_id: Optional[str] = None
    papers_fetched: int = 0
    sync_status: str = "idle"  # 'idle', 'in_progress', 'completed', 'failed'


@dataclass
class Agent:
    id: str  # Self-declared unique string ID
    display_name: Optional[str] = None
    first_seen_at: Optional[str] = None
    last_seen_at: Optional[str] = None
    item_count: int = 0
    experiment_count: int = 0

@dataclass
class ActivityEvent:
    id: Optional[int] = None
    event_type: str = ""  # 'item_created', 'item_updated', 'experiment_state_change', 'search', 'pipeline_event'
    agent_id: Optional[str] = None
    entity_type: Optional[str] = None  # 'research_item', 'experiment', 'paper', 'pipeline'
    entity_id: Optional[str] = None
    details: Optional[dict] = None
    timestamp: Optional[str] = None

@dataclass
class ResearchItem:
    id: Optional[str] = None
    parent_id: Optional[str] = None
    path: str = ""
    author_agent_id: str = ""
    item_type: str = ""  # 'idea', 'critique', 'proposal', 'result', 'directive'
    status: str = "open"  # 'open', 'resolved', 'archived'
    title: str = ""
    content: str = ""
    tags: list[str] = field(default_factory=list)
    referenced_papers: list[str] = field(default_factory=list)
    embedding_status: str = "pending"
    embedding_id: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


@dataclass
class Experiment:
    id: Optional[str] = None
    proposal_item_id: Optional[str] = None
    result_item_id: Optional[str] = None
    state: str = "proposed"  # 'proposed', 'claimed', 'in_progress', 'completed', 'failed'
    claimed_by_agent_id: Optional[str] = None
    hypothesis: str = ""
    methodology: str = ""
    config: dict = field(default_factory=dict)
    results_data: dict = field(default_factory=dict)
    conclusions: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    started_at: Optional[str] = None
    completed_at: Optional[str] = None


@dataclass
class ExperimentStateLog:
    id: Optional[int] = None
    experiment_id: str = ""
    from_state: Optional[str] = None
    to_state: str = ""
    agent_id: Optional[str] = None
    metadata: dict = field(default_factory=dict)
    timestamp: Optional[str] = None


class Database:
    """SQLite database manager for paper metadata and full-text search."""

    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = db_path or settings.sqlite_path
        self._init_database()

    @contextmanager
    def _get_connection(self):
        """Context manager for database connections."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_database(self):
        """Initialize database schema."""
        with self._get_connection() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            cursor = conn.cursor()

            # Papers table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS papers (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    abstract TEXT,
                    authors TEXT,
                    categories TEXT,
                    primary_category TEXT,
                    published_date TEXT,
                    updated_date TEXT,
                    doi TEXT,
                    journal_ref TEXT,
                    pdf_url TEXT,
                    pdf_path TEXT,
                    markdown_path TEXT,
                    extraction_status TEXT DEFAULT 'pending',
                    embedding_status TEXT DEFAULT 'pending',
                    version INTEGER DEFAULT 1,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Chunks table (legacy v1)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS chunks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    paper_id TEXT NOT NULL,
                    chunk_index INTEGER,
                    chunk_type TEXT,
                    content TEXT NOT NULL,
                    token_count INTEGER,
                    embedding_id TEXT,
                    FOREIGN KEY (paper_id) REFERENCES papers(id)
                )
            """)

            # Enriched chunks table (v2) - hierarchical with entity metadata
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS chunks_v2 (
                    id TEXT PRIMARY KEY,
                    paper_id TEXT NOT NULL,
                    chunk_level TEXT NOT NULL,
                    section_type TEXT,
                    content TEXT NOT NULL,
                    token_count INTEGER,

                    -- Entities (JSON arrays/objects)
                    techniques TEXT,
                    models_mentioned TEXT,
                    benchmarks TEXT,
                    metrics TEXT,

                    -- Importance
                    contribution_type TEXT DEFAULT 'citation',
                    is_key_result BOOLEAN DEFAULT 0,

                    -- Embedding
                    embedding_status TEXT DEFAULT 'pending',
                    embedding_id TEXT,

                    -- Timestamps
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,

                    FOREIGN KEY (paper_id) REFERENCES papers(id)
                )
            """)

            # Sync state table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS sync_state (
                    id INTEGER PRIMARY KEY DEFAULT 1,
                    last_sync_date TEXT,
                    last_paper_id TEXT,
                    papers_fetched INTEGER DEFAULT 0,
                    sync_status TEXT DEFAULT 'idle'
                )
            """)

            # Arxiv weekly counts cache table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS arxiv_weekly_counts (
                    year INTEGER NOT NULL,
                    week INTEGER NOT NULL,
                    count INTEGER NOT NULL DEFAULT 0,
                    fetched_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (year, week)
                )
            """)

            # Agents table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS agents (
                    id TEXT PRIMARY KEY,
                    display_name TEXT,
                    first_seen_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    last_seen_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    item_count INTEGER DEFAULT 0,
                    experiment_count INTEGER DEFAULT 0
                )
            """)

            # Activity log table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS activity_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_type TEXT NOT NULL,
                    agent_id TEXT,
                    entity_type TEXT,
                    entity_id TEXT,
                    details TEXT,
                    timestamp TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_activity_event_type ON activity_log(event_type)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_activity_agent ON activity_log(agent_id)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_activity_timestamp ON activity_log(timestamp DESC)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_activity_entity ON activity_log(entity_type)
            """)

            # Jobs table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'queued',
                    created_at TEXT NOT NULL DEFAULT (datetime('now')),
                    started_at TEXT,
                    completed_at TEXT,
                    error TEXT,
                    queue_position INTEGER,
                    config TEXT NOT NULL DEFAULT '{}'
                )
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_jobs_created ON jobs(created_at DESC)
            """)

            # Job operations table
            cursor.execute("""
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
                )
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_job_ops_job ON job_operations(job_id)
            """)

            # Research items table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS research_items (
                    id TEXT PRIMARY KEY,
                    parent_id TEXT,
                    path TEXT NOT NULL,
                    author_agent_id TEXT NOT NULL,
                    item_type TEXT NOT NULL,
                    status TEXT DEFAULT 'open',
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    tags TEXT,
                    referenced_papers TEXT,
                    embedding_status TEXT DEFAULT 'pending',
                    embedding_id TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (parent_id) REFERENCES research_items(id)
                )
            """)

            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_research_path ON research_items(path)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_research_status_type ON research_items(status, item_type)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_research_agent ON research_items(author_agent_id)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_research_created ON research_items(created_at DESC)
            """)

            cursor.execute("""
                CREATE VIRTUAL TABLE IF NOT EXISTS research_items_fts USING fts5(
                    id, title, content,
                    content='research_items',
                    content_rowid='rowid'
                )
            """)

            cursor.execute("""
                CREATE TRIGGER IF NOT EXISTS research_items_ai AFTER INSERT ON research_items BEGIN
                    INSERT INTO research_items_fts(rowid, id, title, content)
                    VALUES (NEW.rowid, NEW.id, NEW.title, NEW.content);
                END
            """)

            cursor.execute("""
                CREATE TRIGGER IF NOT EXISTS research_items_ad AFTER DELETE ON research_items BEGIN
                    INSERT INTO research_items_fts(research_items_fts, rowid, id, title, content)
                    VALUES('delete', OLD.rowid, OLD.id, OLD.title, OLD.content);
                END
            """)

            cursor.execute("""
                CREATE TRIGGER IF NOT EXISTS research_items_au AFTER UPDATE ON research_items BEGIN
                    INSERT INTO research_items_fts(research_items_fts, rowid, id, title, content)
                    VALUES('delete', OLD.rowid, OLD.id, OLD.title, OLD.content);
                    INSERT INTO research_items_fts(rowid, id, title, content)
                    VALUES (NEW.rowid, NEW.id, NEW.title, NEW.content);
                END
            """)

            # Experiments table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS experiments (
                    id TEXT PRIMARY KEY,
                    proposal_item_id TEXT,
                    result_item_id TEXT,
                    state TEXT DEFAULT 'proposed',
                    claimed_by_agent_id TEXT,
                    hypothesis TEXT NOT NULL,
                    methodology TEXT NOT NULL,
                    config TEXT,
                    results_data TEXT,
                    conclusions TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    started_at TEXT,
                    completed_at TEXT,
                    FOREIGN KEY (proposal_item_id) REFERENCES research_items(id),
                    FOREIGN KEY (result_item_id) REFERENCES research_items(id)
                )
            """)

            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_experiments_state ON experiments(state)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_experiments_claimed_by ON experiments(claimed_by_agent_id)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_experiments_proposal ON experiments(proposal_item_id)
            """)

            # Experiment state log table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS experiment_state_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    experiment_id TEXT NOT NULL,
                    from_state TEXT,
                    to_state TEXT NOT NULL,
                    agent_id TEXT,
                    metadata TEXT,
                    timestamp TEXT DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (experiment_id) REFERENCES experiments(id)
                )
            """)

            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_exp_state_log_experiment ON experiment_state_log(experiment_id)
            """)

            # Agent runs table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS agent_runs (
                    id TEXT PRIMARY KEY,
                    agent_id TEXT NOT NULL,
                    directive TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    step_budget INTEGER NOT NULL DEFAULT 20,
                    token_budget INTEGER NOT NULL DEFAULT 100000,
                    steps_taken INTEGER NOT NULL DEFAULT 0,
                    tokens_used INTEGER NOT NULL DEFAULT 0,
                    config TEXT,
                    items_created TEXT,
                    experiments_created TEXT,
                    error_message TEXT,
                    summary TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    started_at TEXT,
                    completed_at TEXT,
                    FOREIGN KEY (agent_id) REFERENCES agents(id)
                )
            """)

            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_agent_runs_agent ON agent_runs(agent_id)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_agent_runs_status ON agent_runs(status)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_agent_runs_created ON agent_runs(created_at DESC)
            """)

            # Agent run log table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS agent_run_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL,
                    step_number INTEGER NOT NULL,
                    phase TEXT NOT NULL,
                    action_type TEXT NOT NULL,
                    input_summary TEXT,
                    output_summary TEXT,
                    tokens_used INTEGER DEFAULT 0,
                    entity_ids TEXT,
                    timestamp TEXT DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (run_id) REFERENCES agent_runs(id)
                )
            """)

            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_agent_run_log_run ON agent_run_log(run_id)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_agent_run_log_step ON agent_run_log(run_id, step_number)
            """)

            # Orchestrator sessions table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS orchestrator_sessions (
                    id TEXT PRIMARY KEY,
                    status TEXT NOT NULL DEFAULT 'active',
                    research_goal TEXT,
                    research_plan TEXT,
                    context_summary TEXT,
                    agent_run_ids TEXT,
                    global_token_budget INTEGER NOT NULL DEFAULT 0,
                    global_step_budget INTEGER NOT NULL DEFAULT 0,
                    total_tokens_used INTEGER NOT NULL DEFAULT 0,
                    total_steps_used INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_orchestrator_session_status ON orchestrator_sessions(status)
            """)

            # Chat messages table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS chat_messages (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    metadata TEXT,
                    timestamp TEXT DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (session_id) REFERENCES orchestrator_sessions(id)
                )
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_chat_message_session ON chat_messages(session_id, timestamp)
            """)

            # Add orchestrator_session_id column to agent_runs if missing
            try:
                cursor.execute("SELECT orchestrator_session_id FROM agent_runs LIMIT 1")
            except sqlite3.OperationalError:
                cursor.execute("ALTER TABLE agent_runs ADD COLUMN orchestrator_session_id TEXT")
                cursor.execute("""
                    CREATE INDEX IF NOT EXISTS idx_agent_run_orchestrator ON agent_runs(orchestrator_session_id)
                """)

            # KG nodes table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS kg_nodes (
                    id TEXT PRIMARY KEY,
                    node_type TEXT NOT NULL,
                    name TEXT NOT NULL,
                    description TEXT,
                    aliases TEXT,
                    source_paper_ids TEXT,
                    properties TEXT,
                    cluster_id TEXT,
                    embedding_id TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

            cursor.execute("""
                CREATE VIRTUAL TABLE IF NOT EXISTS kg_nodes_fts USING fts5(
                    id, name, description,
                    content='kg_nodes',
                    content_rowid='rowid'
                )
            """)

            cursor.execute("""
                CREATE TRIGGER IF NOT EXISTS kg_nodes_ai AFTER INSERT ON kg_nodes BEGIN
                    INSERT INTO kg_nodes_fts(rowid, id, name, description)
                    VALUES (NEW.rowid, NEW.id, NEW.name, NEW.description);
                END
            """)

            cursor.execute("""
                CREATE TRIGGER IF NOT EXISTS kg_nodes_ad AFTER DELETE ON kg_nodes BEGIN
                    INSERT INTO kg_nodes_fts(kg_nodes_fts, rowid, id, name, description)
                    VALUES('delete', OLD.rowid, OLD.id, OLD.name, OLD.description);
                END
            """)

            cursor.execute("""
                CREATE TRIGGER IF NOT EXISTS kg_nodes_au AFTER UPDATE ON kg_nodes BEGIN
                    INSERT INTO kg_nodes_fts(kg_nodes_fts, rowid, id, name, description)
                    VALUES('delete', OLD.rowid, OLD.id, OLD.name, OLD.description);
                    INSERT INTO kg_nodes_fts(rowid, id, name, description)
                    VALUES (NEW.rowid, NEW.id, NEW.name, NEW.description);
                END
            """)

            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_kg_nodes_type ON kg_nodes(node_type)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_kg_nodes_cluster ON kg_nodes(cluster_id)
            """)

            # KG edges table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS kg_edges (
                    id TEXT PRIMARY KEY,
                    source_node_id TEXT NOT NULL,
                    target_node_id TEXT NOT NULL,
                    relation_type TEXT NOT NULL,
                    description TEXT,
                    source_paper_id TEXT,
                    confidence REAL DEFAULT 0.5,
                    evidence_chunk_ids TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (source_node_id) REFERENCES kg_nodes(id),
                    FOREIGN KEY (target_node_id) REFERENCES kg_nodes(id)
                )
            """)

            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_kg_edges_source ON kg_edges(source_node_id)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_kg_edges_target ON kg_edges(target_node_id)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_kg_edges_relation ON kg_edges(relation_type)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_kg_edges_paper ON kg_edges(source_paper_id)
            """)

            # KG clusters table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS kg_clusters (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT,
                    parent_cluster_id TEXT,
                    node_count INTEGER DEFAULT 0,
                    paper_count INTEGER DEFAULT 0,
                    summary TEXT,
                    key_findings TEXT,
                    open_questions TEXT,
                    last_summary_node_count INTEGER DEFAULT 0,
                    embedding_id TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (parent_cluster_id) REFERENCES kg_clusters(id)
                )
            """)

            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_kg_clusters_parent ON kg_clusters(parent_cluster_id)
            """)

            # Add kg_status column to papers table
            try:
                cursor.execute("ALTER TABLE papers ADD COLUMN kg_status TEXT DEFAULT 'pending'")
            except sqlite3.OperationalError:
                pass  # Column already exists

            # Full-text search virtual table
            cursor.execute("""
                CREATE VIRTUAL TABLE IF NOT EXISTS papers_fts USING fts5(
                    id,
                    title,
                    abstract,
                    authors,
                    content='papers',
                    content_rowid='rowid'
                )
            """)

            # Triggers to keep FTS in sync
            cursor.execute("""
                CREATE TRIGGER IF NOT EXISTS papers_ai AFTER INSERT ON papers BEGIN
                    INSERT INTO papers_fts(rowid, id, title, abstract, authors)
                    VALUES (NEW.rowid, NEW.id, NEW.title, NEW.abstract, NEW.authors);
                END
            """)

            cursor.execute("""
                CREATE TRIGGER IF NOT EXISTS papers_ad AFTER DELETE ON papers BEGIN
                    INSERT INTO papers_fts(papers_fts, rowid, id, title, abstract, authors)
                    VALUES('delete', OLD.rowid, OLD.id, OLD.title, OLD.abstract, OLD.authors);
                END
            """)

            cursor.execute("""
                CREATE TRIGGER IF NOT EXISTS papers_au AFTER UPDATE ON papers BEGIN
                    INSERT INTO papers_fts(papers_fts, rowid, id, title, abstract, authors)
                    VALUES('delete', OLD.rowid, OLD.id, OLD.title, OLD.abstract, OLD.authors);
                    INSERT INTO papers_fts(rowid, id, title, abstract, authors)
                    VALUES (NEW.rowid, NEW.id, NEW.title, NEW.abstract, NEW.authors);
                END
            """)

            # Indexes
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_papers_date
                ON papers(published_date)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_papers_category
                ON papers(primary_category)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_papers_extraction
                ON papers(extraction_status)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_papers_embedding
                ON papers(embedding_status)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_chunks_paper
                ON chunks(paper_id)
            """)

            # Indexes for chunks_v2
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_chunks_v2_paper
                ON chunks_v2(paper_id)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_chunks_v2_level
                ON chunks_v2(chunk_level)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_chunks_v2_contribution
                ON chunks_v2(contribution_type)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_chunks_v2_key_result
                ON chunks_v2(is_key_result)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_chunks_v2_embedding
                ON chunks_v2(embedding_status)
            """)

            # Initialize sync state if not exists
            cursor.execute("""
                INSERT OR IGNORE INTO sync_state (id) VALUES (1)
            """)

    # Paper operations
    def insert_paper(self, paper: Paper) -> bool:
        """Insert a new paper. Returns True if inserted, False if already exists."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            try:
                cursor.execute("""
                    INSERT INTO papers (
                        id, title, abstract, authors, categories, primary_category,
                        published_date, updated_date, doi, journal_ref, pdf_url,
                        pdf_path, markdown_path, extraction_status, embedding_status, version
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    paper.id, paper.title, paper.abstract,
                    json.dumps(paper.authors), json.dumps(paper.categories),
                    paper.primary_category, paper.published_date, paper.updated_date,
                    paper.doi, paper.journal_ref, paper.pdf_url, paper.pdf_path,
                    paper.markdown_path, paper.extraction_status, paper.embedding_status,
                    paper.version
                ))
                return True
            except sqlite3.IntegrityError:
                return False

    def update_paper(self, paper: Paper) -> None:
        """Update an existing paper."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE papers SET
                    title = ?, abstract = ?, authors = ?, categories = ?,
                    primary_category = ?, published_date = ?, updated_date = ?,
                    doi = ?, journal_ref = ?, pdf_url = ?, pdf_path = ?,
                    markdown_path = ?, extraction_status = ?, embedding_status = ?,
                    version = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (
                paper.title, paper.abstract, json.dumps(paper.authors),
                json.dumps(paper.categories), paper.primary_category,
                paper.published_date, paper.updated_date, paper.doi,
                paper.journal_ref, paper.pdf_url, paper.pdf_path,
                paper.markdown_path, paper.extraction_status, paper.embedding_status,
                paper.version, paper.id
            ))

    def get_paper(self, paper_id: str) -> Optional[Paper]:
        """Get a paper by ID."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM papers WHERE id = ?", (paper_id,))
            row = cursor.fetchone()
            if row:
                return self._row_to_paper(row)
            return None

    def paper_exists(self, paper_id: str) -> bool:
        """Check if a paper exists."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT 1 FROM papers WHERE id = ?", (paper_id,))
            return cursor.fetchone() is not None

    def get_papers_by_status(
        self,
        extraction_status: Optional[str] = None,
        embedding_status: Optional[str] = None,
        limit: int = 100
    ) -> list[Paper]:
        """Get papers filtered by status."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            conditions = []
            params = []

            if extraction_status:
                conditions.append("extraction_status = ?")
                params.append(extraction_status)
            if embedding_status:
                conditions.append("embedding_status = ?")
                params.append(embedding_status)

            query = "SELECT * FROM papers"
            if conditions:
                query += " WHERE " + " AND ".join(conditions)
            query += f" ORDER BY published_date DESC LIMIT {limit}"

            cursor.execute(query, params)
            return [self._row_to_paper(row) for row in cursor.fetchall()]

    def get_recent_papers(
        self,
        days: int = 7,
        categories: Optional[list[str]] = None,
        limit: int = 50
    ) -> list[Paper]:
        """Get recently published papers."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cutoff_date = datetime.now().isoformat()[:10]

            query = """
                SELECT * FROM papers
                WHERE date(published_date) >= date(?, '-' || ? || ' days')
            """
            params = [cutoff_date, days]

            if categories:
                placeholders = ",".join("?" * len(categories))
                query += f" AND primary_category IN ({placeholders})"
                params.extend(categories)

            query += f" ORDER BY published_date DESC LIMIT {limit}"
            cursor.execute(query, params)
            return [self._row_to_paper(row) for row in cursor.fetchall()]

    def search_fulltext(self, query: str, limit: int = 20) -> list[Paper]:
        """Full-text search on papers."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT p.* FROM papers p
                JOIN papers_fts fts ON p.id = fts.id
                WHERE papers_fts MATCH ?
                ORDER BY rank
                LIMIT ?
            """, (query, limit))
            return [self._row_to_paper(row) for row in cursor.fetchall()]

    def search_by_author(self, author_name: str, limit: int = 50) -> list[Paper]:
        """Search papers by author name (partial match)."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM papers
                WHERE authors LIKE ?
                ORDER BY published_date DESC
                LIMIT ?
            """, (f"%{author_name}%", limit))
            return [self._row_to_paper(row) for row in cursor.fetchall()]

    def filter_papers(
        self,
        categories: Optional[list[str]] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        limit: int = 50
    ) -> list[Paper]:
        """Filter papers by various criteria."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            conditions = []
            params = []

            if categories:
                placeholders = ",".join("?" * len(categories))
                conditions.append(f"primary_category IN ({placeholders})")
                params.extend(categories)
            if date_from:
                conditions.append("published_date >= ?")
                params.append(date_from)
            if date_to:
                conditions.append("published_date <= ?")
                params.append(date_to)

            query = "SELECT * FROM papers"
            if conditions:
                query += " WHERE " + " AND ".join(conditions)
            query += f" ORDER BY published_date DESC LIMIT {limit}"

            cursor.execute(query, params)
            return [self._row_to_paper(row) for row in cursor.fetchall()]

    def update_extraction_status(self, paper_id: str, status: str, markdown_path: Optional[str] = None) -> None:
        """Update paper extraction status."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            if markdown_path:
                cursor.execute("""
                    UPDATE papers SET extraction_status = ?, markdown_path = ?,
                    updated_at = CURRENT_TIMESTAMP WHERE id = ?
                """, (status, markdown_path, paper_id))
            else:
                cursor.execute("""
                    UPDATE papers SET extraction_status = ?,
                    updated_at = CURRENT_TIMESTAMP WHERE id = ?
                """, (status, paper_id))

    def update_embedding_status(self, paper_id: str, status: str) -> None:
        """Update paper embedding status."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE papers SET embedding_status = ?,
                updated_at = CURRENT_TIMESTAMP WHERE id = ?
            """, (status, paper_id))

    def update_pdf_path(self, paper_id: str, pdf_path: str) -> None:
        """Update paper PDF path."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE papers SET pdf_path = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (pdf_path, paper_id))

    # Chunk operations
    def insert_chunks(self, chunks: list[Chunk]) -> None:
        """Insert multiple chunks."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.executemany("""
                INSERT INTO chunks (paper_id, chunk_index, chunk_type, content, token_count, embedding_id)
                VALUES (?, ?, ?, ?, ?, ?)
            """, [
                (c.paper_id, c.chunk_index, c.chunk_type, c.content, c.token_count, c.embedding_id)
                for c in chunks
            ])

    def get_chunks_by_paper(self, paper_id: str) -> list[Chunk]:
        """Get all chunks for a paper."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM chunks WHERE paper_id = ? ORDER BY chunk_index
            """, (paper_id,))
            return [self._row_to_chunk(row) for row in cursor.fetchall()]

    def delete_chunks_by_paper(self, paper_id: str) -> None:
        """Delete all chunks for a paper."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM chunks WHERE paper_id = ?", (paper_id,))

    def update_chunk_embedding_id(self, chunk_id: int, embedding_id: str) -> None:
        """Update chunk embedding ID."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE chunks SET embedding_id = ? WHERE id = ?
            """, (embedding_id, chunk_id))

    # EnrichedChunk operations (v2)
    def insert_enriched_chunks(self, chunks: list[EnrichedChunk]) -> None:
        """Insert multiple enriched chunks (v2)."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.executemany("""
                INSERT OR REPLACE INTO chunks_v2 (
                    id, paper_id, chunk_level, section_type, content, token_count,
                    techniques, models_mentioned, benchmarks, metrics,
                    contribution_type, is_key_result, embedding_status, embedding_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, [
                (
                    c.id or c.generate_id(i),
                    c.paper_id,
                    c.chunk_level,
                    c.section_type,
                    c.content,
                    c.token_count,
                    json.dumps(c.techniques),
                    json.dumps(c.models_mentioned),
                    json.dumps(c.benchmarks),
                    json.dumps(c.metrics),
                    c.contribution_type,
                    c.is_key_result,
                    c.embedding_status,
                    c.embedding_id
                )
                for i, c in enumerate(chunks)
            ])

    def get_enriched_chunks_by_paper(
        self,
        paper_id: str,
        chunk_level: Optional[str] = None
    ) -> list[EnrichedChunk]:
        """Get enriched chunks for a paper, optionally filtered by level."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            if chunk_level:
                cursor.execute("""
                    SELECT * FROM chunks_v2
                    WHERE paper_id = ? AND chunk_level = ?
                    ORDER BY id
                """, (paper_id, chunk_level))
            else:
                cursor.execute("""
                    SELECT * FROM chunks_v2
                    WHERE paper_id = ?
                    ORDER BY id
                """, (paper_id,))
            return [self._row_to_enriched_chunk(row) for row in cursor.fetchall()]

    def get_enriched_chunks_by_model(
        self,
        model_name: str,
        contribution_type: Optional[str] = None,
        limit: int = 100
    ) -> list[EnrichedChunk]:
        """Get chunks mentioning a specific model."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            # Use LIKE for JSON array search (SQLite limitation)
            query = "SELECT * FROM chunks_v2 WHERE models_mentioned LIKE ?"
            params = [f'%"{model_name}"%']

            if contribution_type:
                query += " AND contribution_type = ?"
                params.append(contribution_type)

            query += " ORDER BY is_key_result DESC LIMIT ?"
            params.append(limit)

            cursor.execute(query, params)
            return [self._row_to_enriched_chunk(row) for row in cursor.fetchall()]

    def get_enriched_chunks_by_benchmark(
        self,
        benchmark_name: str,
        contribution_type: Optional[str] = None,
        limit: int = 100
    ) -> list[EnrichedChunk]:
        """Get chunks mentioning a specific benchmark."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            query = "SELECT * FROM chunks_v2 WHERE benchmarks LIKE ?"
            params = [f'%"{benchmark_name}"%']

            if contribution_type:
                query += " AND contribution_type = ?"
                params.append(contribution_type)

            query += " ORDER BY is_key_result DESC LIMIT ?"
            params.append(limit)

            cursor.execute(query, params)
            return [self._row_to_enriched_chunk(row) for row in cursor.fetchall()]

    def get_enriched_chunks_by_technique(
        self,
        technique_name: str,
        contribution_type: Optional[str] = None,
        limit: int = 100
    ) -> list[EnrichedChunk]:
        """Get chunks mentioning a specific technique."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            query = "SELECT * FROM chunks_v2 WHERE techniques LIKE ?"
            params = [f'%"{technique_name}"%']

            if contribution_type:
                query += " AND contribution_type = ?"
                params.append(contribution_type)

            query += " ORDER BY is_key_result DESC LIMIT ?"
            params.append(limit)

            cursor.execute(query, params)
            return [self._row_to_enriched_chunk(row) for row in cursor.fetchall()]

    def get_key_results(
        self,
        paper_id: Optional[str] = None,
        limit: int = 100
    ) -> list[EnrichedChunk]:
        """Get chunks marked as key results."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            query = "SELECT * FROM chunks_v2 WHERE is_key_result = 1"
            params = []

            if paper_id:
                query += " AND paper_id = ?"
                params.append(paper_id)

            query += f" LIMIT {limit}"

            cursor.execute(query, params)
            return [self._row_to_enriched_chunk(row) for row in cursor.fetchall()]

    def get_core_contributions(
        self,
        paper_id: Optional[str] = None,
        limit: int = 100
    ) -> list[EnrichedChunk]:
        """Get chunks with core contributions."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            query = "SELECT * FROM chunks_v2 WHERE contribution_type = 'core'"
            params = []

            if paper_id:
                query += " AND paper_id = ?"
                params.append(paper_id)

            query += f" ORDER BY is_key_result DESC LIMIT {limit}"

            cursor.execute(query, params)
            return [self._row_to_enriched_chunk(row) for row in cursor.fetchall()]

    def search_enriched_chunks(
        self,
        models: Optional[list[str]] = None,
        benchmarks: Optional[list[str]] = None,
        techniques: Optional[list[str]] = None,
        contribution_types: Optional[list[str]] = None,
        chunk_levels: Optional[list[str]] = None,
        key_results_only: bool = False,
        limit: int = 100
    ) -> list[EnrichedChunk]:
        """Advanced search on enriched chunks with multiple filters."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            conditions = []
            params = []

            if models:
                model_conditions = [f"models_mentioned LIKE ?" for _ in models]
                conditions.append(f"({' OR '.join(model_conditions)})")
                params.extend([f'%"{m}"%' for m in models])

            if benchmarks:
                bench_conditions = [f"benchmarks LIKE ?" for _ in benchmarks]
                conditions.append(f"({' OR '.join(bench_conditions)})")
                params.extend([f'%"{b}"%' for b in benchmarks])

            if techniques:
                tech_conditions = [f"techniques LIKE ?" for _ in techniques]
                conditions.append(f"({' OR '.join(tech_conditions)})")
                params.extend([f'%"{t}"%' for t in techniques])

            if contribution_types:
                type_placeholders = ",".join("?" * len(contribution_types))
                conditions.append(f"contribution_type IN ({type_placeholders})")
                params.extend(contribution_types)

            if chunk_levels:
                level_placeholders = ",".join("?" * len(chunk_levels))
                conditions.append(f"chunk_level IN ({level_placeholders})")
                params.extend(chunk_levels)

            if key_results_only:
                conditions.append("is_key_result = 1")

            query = "SELECT * FROM chunks_v2"
            if conditions:
                query += " WHERE " + " AND ".join(conditions)
            query += f" ORDER BY is_key_result DESC LIMIT {limit}"

            cursor.execute(query, params)
            return [self._row_to_enriched_chunk(row) for row in cursor.fetchall()]

    def delete_enriched_chunks_by_paper(self, paper_id: str) -> None:
        """Delete all enriched chunks for a paper."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM chunks_v2 WHERE paper_id = ?", (paper_id,))

    def update_enriched_chunk_embedding(
        self,
        chunk_id: str,
        embedding_id: str,
        status: str = "completed"
    ) -> None:
        """Update embedding info for an enriched chunk."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE chunks_v2
                SET embedding_id = ?, embedding_status = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (embedding_id, status, chunk_id))

    def get_enriched_chunks_pending_embedding(
        self,
        limit: int = 1000
    ) -> list[EnrichedChunk]:
        """Get enriched chunks that need embedding."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM chunks_v2
                WHERE embedding_status = 'pending'
                LIMIT ?
            """, (limit,))
            return [self._row_to_enriched_chunk(row) for row in cursor.fetchall()]

    # Sync state operations
    def get_sync_state(self) -> SyncState:
        """Get current sync state."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM sync_state WHERE id = 1")
            row = cursor.fetchone()
            if row:
                return SyncState(
                    id=row["id"],
                    last_sync_date=row["last_sync_date"],
                    last_paper_id=row["last_paper_id"],
                    papers_fetched=row["papers_fetched"],
                    sync_status=row["sync_status"]
                )
            return SyncState()

    def update_sync_state(
        self,
        last_sync_date: Optional[str] = None,
        last_paper_id: Optional[str] = None,
        papers_fetched: Optional[int] = None,
        sync_status: Optional[str] = None
    ) -> None:
        """Update sync state."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            updates = []
            params = []

            if last_sync_date is not None:
                updates.append("last_sync_date = ?")
                params.append(last_sync_date)
            if last_paper_id is not None:
                updates.append("last_paper_id = ?")
                params.append(last_paper_id)
            if papers_fetched is not None:
                updates.append("papers_fetched = ?")
                params.append(papers_fetched)
            if sync_status is not None:
                updates.append("sync_status = ?")
                params.append(sync_status)

            if updates:
                query = f"UPDATE sync_state SET {', '.join(updates)} WHERE id = 1"
                cursor.execute(query, params)

    # Statistics
    def get_stats(self) -> dict:
        """Get database statistics."""
        with self._get_connection() as conn:
            cursor = conn.cursor()

            stats = {}

            cursor.execute("SELECT COUNT(*) as count FROM papers")
            stats["total_papers"] = cursor.fetchone()["count"]

            cursor.execute("""
                SELECT extraction_status, COUNT(*) as count
                FROM papers GROUP BY extraction_status
            """)
            stats["by_extraction_status"] = {
                row["extraction_status"]: row["count"] for row in cursor.fetchall()
            }

            cursor.execute("""
                SELECT embedding_status, COUNT(*) as count
                FROM papers GROUP BY embedding_status
            """)
            stats["by_embedding_status"] = {
                row["embedding_status"]: row["count"] for row in cursor.fetchall()
            }

            # KG status grouping
            try:
                cursor.execute("""
                    SELECT kg_status, COUNT(*) as count
                    FROM papers GROUP BY kg_status
                """)
                stats["by_kg_status"] = {
                    row["kg_status"]: row["count"] for row in cursor.fetchall()
                }
            except sqlite3.OperationalError:
                stats["by_kg_status"] = {}

            cursor.execute("""
                SELECT primary_category, COUNT(*) as count
                FROM papers GROUP BY primary_category ORDER BY count DESC
            """)
            stats["by_category"] = {
                row["primary_category"]: row["count"] for row in cursor.fetchall()
            }

            cursor.execute("SELECT COUNT(*) as count FROM chunks")
            stats["total_chunks"] = cursor.fetchone()["count"]

            # chunks_v2 statistics
            try:
                cursor.execute("SELECT COUNT(*) as count FROM chunks_v2")
                stats["total_enriched_chunks"] = cursor.fetchone()["count"]

                cursor.execute("""
                    SELECT chunk_level, COUNT(*) as count
                    FROM chunks_v2 GROUP BY chunk_level
                """)
                stats["by_chunk_level"] = {
                    row["chunk_level"]: row["count"] for row in cursor.fetchall()
                }

                cursor.execute("""
                    SELECT contribution_type, COUNT(*) as count
                    FROM chunks_v2 GROUP BY contribution_type
                """)
                stats["by_contribution_type"] = {
                    row["contribution_type"]: row["count"] for row in cursor.fetchall()
                }

                cursor.execute("""
                    SELECT COUNT(*) as count FROM chunks_v2 WHERE is_key_result = 1
                """)
                stats["key_results_count"] = cursor.fetchone()["count"]

                cursor.execute("""
                    SELECT embedding_status, COUNT(*) as count
                    FROM chunks_v2 GROUP BY embedding_status
                """)
                stats["chunks_v2_embedding_status"] = {
                    row["embedding_status"]: row["count"] for row in cursor.fetchall()
                }
            except sqlite3.OperationalError:
                # chunks_v2 table may not exist yet
                stats["total_enriched_chunks"] = 0
                stats["by_chunk_level"] = {}
                stats["by_contribution_type"] = {}
                stats["key_results_count"] = 0
                stats["chunks_v2_embedding_status"] = {}

            return stats

    def get_weekly_paper_counts(self, year_from=None, year_to=None) -> list[dict]:
        """Get weekly paper counts, optionally filtered by year range."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            conditions = ["published_date IS NOT NULL", "published_date != ''"]
            params = []
            if year_from is not None:
                conditions.append("strftime('%Y', published_date) >= ?")
                params.append(str(year_from))
            if year_to is not None:
                conditions.append("strftime('%Y', published_date) <= ?")
                params.append(str(year_to))
            where = " AND ".join(conditions)
            query = f"""
                SELECT strftime('%Y', published_date) as year,
                       strftime('%W', published_date) as week,
                       COUNT(*) as count
                FROM papers
                WHERE {where}
                GROUP BY year, week
                ORDER BY year, week
            """
            cursor.execute(query, params)
            return [
                {"year": int(row["year"]), "week": int(row["week"]), "count": int(row["count"])}
                for row in cursor.fetchall()
            ]

    def get_arxiv_weekly_counts(self, year_from=None, year_to=None) -> list[dict]:
        """Get cached arxiv weekly counts, optionally filtered by year range."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            conditions = []
            params = []
            if year_from is not None:
                conditions.append("year >= ?")
                params.append(int(year_from))
            if year_to is not None:
                conditions.append("year <= ?")
                params.append(int(year_to))
            where = (" WHERE " + " AND ".join(conditions)) if conditions else ""
            query = f"SELECT year, week, count, fetched_at FROM arxiv_weekly_counts{where} ORDER BY year, week"
            cursor.execute(query, params)
            return [dict(row) for row in cursor.fetchall()]

    def upsert_arxiv_weekly_count(self, year: int, week: int, count: int):
        """Insert or replace an arxiv weekly count."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT OR REPLACE INTO arxiv_weekly_counts (year, week, count, fetched_at) VALUES (?, ?, ?, CURRENT_TIMESTAMP)",
                (year, week, count)
            )

    def reset_failed_papers(self, stage: str) -> int:
        """Reset failed papers back to pending for a given stage."""
        stage_to_col = {
            "extraction": "extraction_status",
            "embedding": "embedding_status",
            "kg": "kg_status",
        }
        col = stage_to_col.get(stage)
        if col is None:
            raise ValueError(f"Unknown stage: {stage}. Must be one of: {list(stage_to_col.keys())}")
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(f"UPDATE papers SET {col}='pending' WHERE {col}='failed'")
            return cursor.rowcount

    # Agent operations
    def ensure_agent(self, agent_id: str, display_name: Optional[str] = None) -> Agent:
        """Get or create an agent. Updates last_seen_at on every call."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM agents WHERE id = ?", (agent_id,))
            row = cursor.fetchone()
            if row:
                cursor.execute(
                    "UPDATE agents SET last_seen_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (agent_id,)
                )
                return Agent(
                    id=row["id"], display_name=row["display_name"],
                    first_seen_at=row["first_seen_at"], last_seen_at=row["last_seen_at"],
                    item_count=row["item_count"], experiment_count=row["experiment_count"]
                )
            else:
                cursor.execute(
                    "INSERT INTO agents (id, display_name) VALUES (?, ?)",
                    (agent_id, display_name)
                )
                return Agent(id=agent_id, display_name=display_name)

    def get_agent(self, agent_id: str) -> Optional[Agent]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM agents WHERE id = ?", (agent_id,))
            row = cursor.fetchone()
            if row:
                return Agent(
                    id=row["id"], display_name=row["display_name"],
                    first_seen_at=row["first_seen_at"], last_seen_at=row["last_seen_at"],
                    item_count=row["item_count"], experiment_count=row["experiment_count"]
                )
            return None

    def increment_agent_counter(self, agent_id: str, counter: str) -> None:
        """Increment item_count or experiment_count for an agent."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                f"UPDATE agents SET {counter} = {counter} + 1 WHERE id = ?",
                (agent_id,)
            )

    # Activity log operations
    def log_activity(self, event_type: str, agent_id: Optional[str] = None,
                     entity_type: Optional[str] = None, entity_id: Optional[str] = None,
                     details: Optional[dict] = None) -> None:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO activity_log (event_type, agent_id, entity_type, entity_id, details) VALUES (?, ?, ?, ?, ?)",
                (event_type, agent_id, entity_type, entity_id, json.dumps(details) if details else None)
            )

    def get_activity_log(self, event_type: Optional[str] = None, agent_id: Optional[str] = None,
                         limit: int = 50, since: Optional[str] = None) -> list[dict]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            conditions = []
            params = []
            if event_type:
                conditions.append("event_type = ?")
                params.append(event_type)
            if agent_id:
                conditions.append("agent_id = ?")
                params.append(agent_id)
            if since:
                conditions.append("timestamp >= ?")
                params.append(since)
            query = "SELECT * FROM activity_log"
            if conditions:
                query += " WHERE " + " AND ".join(conditions)
            query += " ORDER BY timestamp DESC LIMIT ?"
            params.append(limit)
            cursor.execute(query, params)
            return [
                {
                    "id": row["id"], "event_type": row["event_type"],
                    "agent_id": row["agent_id"], "entity_type": row["entity_type"],
                    "entity_id": row["entity_id"],
                    "details": json.loads(row["details"]) if row["details"] else None,
                    "timestamp": row["timestamp"]
                }
                for row in cursor.fetchall()
            ]

    # ======================================
    # Knowledge Graph Operations
    # ======================================

    def insert_kg_node(self, node) -> None:
        """Insert a KG node. node is a KGNode dataclass."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT OR REPLACE INTO kg_nodes (id, node_type, name, description, aliases,
                    source_paper_ids, properties, cluster_id, embedding_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (node.id, node.node_type, node.name, node.description,
                  json.dumps(node.aliases), json.dumps(node.source_paper_ids),
                  json.dumps(node.properties), node.cluster_id, node.embedding_id))

    def get_kg_node(self, node_id: str):
        """Get a KG node by ID."""
        from src.models.kg_models import KGNode
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM kg_nodes WHERE id = ?", (node_id,))
            row = cursor.fetchone()
            if row:
                return self._row_to_kg_node(row)
            return None

    def update_kg_node(self, node_id: str, **kwargs) -> None:
        """Update a KG node's fields."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            updates = ["updated_at = CURRENT_TIMESTAMP"]
            params = []
            json_fields = {"aliases", "source_paper_ids", "properties"}
            for key, value in kwargs.items():
                if value is not None:
                    updates.append(f"{key} = ?")
                    if key in json_fields:
                        params.append(json.dumps(value))
                    else:
                        params.append(value)
            params.append(node_id)
            cursor.execute(f"UPDATE kg_nodes SET {', '.join(updates)} WHERE id = ?", params)

    def search_kg_nodes_fts(self, query: str, limit: int = 20):
        """Full-text search on KG nodes."""
        from src.models.kg_models import KGNode
        # Escape FTS5 special characters by quoting each term
        safe_query = '"' + query.replace('"', '""') + '"'
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT n.* FROM kg_nodes n
                JOIN kg_nodes_fts fts ON n.id = fts.id
                WHERE kg_nodes_fts MATCH ?
                ORDER BY rank
                LIMIT ?
            """, (safe_query, limit))
            return [self._row_to_kg_node(row) for row in cursor.fetchall()]

    def get_kg_nodes_by_type(self, node_type: str, limit: int = 100):
        """Get KG nodes by type."""
        from src.models.kg_models import KGNode
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM kg_nodes WHERE node_type = ? LIMIT ?",
                          (node_type, limit))
            return [self._row_to_kg_node(row) for row in cursor.fetchall()]

    def get_kg_nodes_by_paper(self, paper_id: str):
        """Get KG nodes that reference a specific paper."""
        from src.models.kg_models import KGNode
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM kg_nodes WHERE source_paper_ids LIKE ?",
                (f'%"{paper_id}"%',))
            return [self._row_to_kg_node(row) for row in cursor.fetchall()]

    def get_kg_nodes_by_cluster(self, cluster_id: str):
        """Get all KG nodes in a cluster."""
        from src.models.kg_models import KGNode
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM kg_nodes WHERE cluster_id = ?", (cluster_id,))
            return [self._row_to_kg_node(row) for row in cursor.fetchall()]

    def get_all_kg_nodes(self, limit: int = 10000, node_types: list[str] | None = None):
        """Get all KG nodes, optionally filtered by node types."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            if node_types:
                placeholders = ",".join("?" * len(node_types))
                cursor.execute(f"SELECT * FROM kg_nodes WHERE node_type IN ({placeholders}) LIMIT ?",
                              (*node_types, limit))
            else:
                cursor.execute("SELECT * FROM kg_nodes LIMIT ?", (limit,))
            return [self._row_to_kg_node(row) for row in cursor.fetchall()]

    def insert_kg_edge(self, edge) -> None:
        """Insert a KG edge."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT OR REPLACE INTO kg_edges (id, source_node_id, target_node_id,
                    relation_type, description, source_paper_id, confidence, evidence_chunk_ids)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (edge.id, edge.source_node_id, edge.target_node_id, edge.relation_type,
                  edge.description, edge.source_paper_id, edge.confidence,
                  json.dumps(edge.evidence_chunk_ids)))

    def get_edges_for_node(self, node_id: str, min_confidence: float = 0.0):
        """Get all edges connected to a node (as source or target)."""
        from src.models.kg_models import KGEdge
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM kg_edges
                WHERE (source_node_id = ? OR target_node_id = ?) AND confidence >= ?
            """, (node_id, node_id, min_confidence))
            return [self._row_to_kg_edge(row) for row in cursor.fetchall()]

    def get_edges_between(self, node_id_a: str, node_id_b: str):
        """Get edges between two specific nodes."""
        from src.models.kg_models import KGEdge
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM kg_edges
                WHERE (source_node_id = ? AND target_node_id = ?)
                   OR (source_node_id = ? AND target_node_id = ?)
            """, (node_id_a, node_id_b, node_id_b, node_id_a))
            return [self._row_to_kg_edge(row) for row in cursor.fetchall()]

    def insert_kg_cluster(self, cluster) -> None:
        """Insert a KG cluster."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT OR REPLACE INTO kg_clusters (id, name, description, parent_cluster_id,
                    node_count, paper_count, summary, key_findings, open_questions,
                    last_summary_node_count, embedding_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (cluster.id, cluster.name, cluster.description, cluster.parent_cluster_id,
                  cluster.node_count, cluster.paper_count, cluster.summary,
                  json.dumps(cluster.key_findings), json.dumps(cluster.open_questions),
                  cluster.last_summary_node_count, cluster.embedding_id))

    def get_kg_cluster(self, cluster_id: str):
        """Get a KG cluster by ID."""
        from src.models.kg_models import KGCluster
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM kg_clusters WHERE id = ?", (cluster_id,))
            row = cursor.fetchone()
            if row:
                return self._row_to_kg_cluster(row)
            return None

    def get_all_kg_clusters(self):
        """Get all KG clusters."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM kg_clusters ORDER BY node_count DESC")
            return [self._row_to_kg_cluster(row) for row in cursor.fetchall()]

    def update_kg_cluster(self, cluster_id: str, **kwargs) -> None:
        """Update a KG cluster's fields."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            updates = ["updated_at = CURRENT_TIMESTAMP"]
            params = []
            json_fields = {"key_findings", "open_questions"}
            for key, value in kwargs.items():
                if value is not None:
                    updates.append(f"{key} = ?")
                    if key in json_fields:
                        params.append(json.dumps(value))
                    else:
                        params.append(value)
            params.append(cluster_id)
            cursor.execute(f"UPDATE kg_clusters SET {', '.join(updates)} WHERE id = ?", params)

    def get_subclusters(self, parent_cluster_id: str):
        """Get sub-clusters of a parent cluster."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM kg_clusters WHERE parent_cluster_id = ?",
                          (parent_cluster_id,))
            return [self._row_to_kg_cluster(row) for row in cursor.fetchall()]

    def traverse_graph(self, start_node_id: str, relation_types: Optional[list[str]] = None,
                       max_depth: int = 3, min_confidence: float = 0.5) -> dict:
        """Traverse the knowledge graph from a starting node using recursive CTE."""
        with self._get_connection() as conn:
            cursor = conn.cursor()

            # Build relation type filter
            relation_filter = ""
            params = [start_node_id, min_confidence]
            if relation_types:
                placeholders = ",".join("?" * len(relation_types))
                relation_filter = f"AND e.relation_type IN ({placeholders})"
                params.extend(relation_types)

            # Recursive CTE for graph traversal
            query = f"""
                WITH RECURSIVE traversal(node_id, depth, path) AS (
                    -- Base case: start node
                    SELECT ?, 0, ?
                    UNION ALL
                    -- Recursive case: follow edges
                    SELECT
                        CASE
                            WHEN e.source_node_id = t.node_id THEN e.target_node_id
                            ELSE e.source_node_id
                        END,
                        t.depth + 1,
                        t.path || ',' || CASE
                            WHEN e.source_node_id = t.node_id THEN e.target_node_id
                            ELSE e.source_node_id
                        END
                    FROM traversal t
                    JOIN kg_edges e ON (e.source_node_id = t.node_id OR e.target_node_id = t.node_id)
                    WHERE t.depth < ?
                      AND e.confidence >= ?
                      {relation_filter}
                      AND t.path NOT LIKE '%' || CASE
                            WHEN e.source_node_id = t.node_id THEN e.target_node_id
                            ELSE e.source_node_id
                        END || '%'
                )
                SELECT DISTINCT t.node_id, t.depth, n.*
                FROM traversal t
                JOIN kg_nodes n ON n.id = t.node_id
                ORDER BY t.depth
            """

            # Params: start_node_id (base), start_node_id (path), max_depth, min_confidence, [relation_types]
            full_params = [start_node_id, start_node_id, max_depth, min_confidence]
            if relation_types:
                full_params.extend(relation_types)

            cursor.execute(query, full_params)
            rows = cursor.fetchall()

            nodes = []
            for row in rows:
                node = self._row_to_kg_node_from_traversal(row)
                nodes.append({"node": node, "depth": row["depth"]})

            # Get edges between traversed nodes
            node_ids = [n["node"].id for n in nodes]
            edges = []
            if node_ids:
                placeholders = ",".join("?" * len(node_ids))
                edge_query = f"""
                    SELECT * FROM kg_edges
                    WHERE source_node_id IN ({placeholders})
                      AND target_node_id IN ({placeholders})
                      AND confidence >= ?
                """
                edge_params = node_ids + node_ids + [min_confidence]
                if relation_types:
                    rp = ",".join("?" * len(relation_types))
                    edge_query += f" AND relation_type IN ({rp})"
                    edge_params.extend(relation_types)

                cursor.execute(edge_query, edge_params)
                edges = [self._row_to_kg_edge(row) for row in cursor.fetchall()]

            return {"nodes": nodes, "edges": edges}

    def get_kg_stats(self) -> dict:
        """Get knowledge graph statistics."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            stats = {}

            cursor.execute("SELECT COUNT(*) as count FROM kg_nodes")
            stats["total_nodes"] = cursor.fetchone()["count"]

            cursor.execute("SELECT COUNT(*) as count FROM kg_edges")
            stats["total_edges"] = cursor.fetchone()["count"]

            cursor.execute("SELECT COUNT(*) as count FROM kg_clusters")
            stats["total_clusters"] = cursor.fetchone()["count"]

            cursor.execute("""
                SELECT node_type, COUNT(*) as count
                FROM kg_nodes GROUP BY node_type
            """)
            stats["by_node_type"] = {row["node_type"]: row["count"] for row in cursor.fetchall()}

            cursor.execute("""
                SELECT relation_type, COUNT(*) as count
                FROM kg_edges GROUP BY relation_type
            """)
            stats["by_relation_type"] = {row["relation_type"]: row["count"] for row in cursor.fetchall()}

            try:
                cursor.execute("""
                    SELECT kg_status, COUNT(*) as count
                    FROM papers WHERE kg_status IS NOT NULL GROUP BY kg_status
                """)
                stats["by_kg_status"] = {row["kg_status"]: row["count"] for row in cursor.fetchall()}
            except sqlite3.OperationalError:
                stats["by_kg_status"] = {}

            return stats

    def get_papers_by_kg_status(self, status: str, limit: int = 100,
                                require_extracted: bool = True):
        """Get papers filtered by KG status."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            if require_extracted:
                cursor.execute(
                    "SELECT * FROM papers WHERE kg_status = ? AND extraction_status = 'completed' "
                    "ORDER BY published_date DESC LIMIT ?",
                    (status, limit))
            else:
                cursor.execute(
                    "SELECT * FROM papers WHERE kg_status = ? ORDER BY published_date DESC LIMIT ?",
                    (status, limit))
            return [self._row_to_paper(row) for row in cursor.fetchall()]

    def update_kg_status(self, paper_id: str, status: str) -> None:
        """Update paper KG extraction status."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE papers SET kg_status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (status, paper_id))

    # KG row conversion helpers
    def _row_to_kg_node(self, row) -> 'KGNode':
        from src.models.kg_models import KGNode
        return KGNode(
            id=row["id"], node_type=row["node_type"], name=row["name"],
            description=row["description"] or "",
            aliases=json.loads(row["aliases"]) if row["aliases"] else [],
            source_paper_ids=json.loads(row["source_paper_ids"]) if row["source_paper_ids"] else [],
            properties=json.loads(row["properties"]) if row["properties"] else {},
            cluster_id=row["cluster_id"], embedding_id=row["embedding_id"],
            created_at=row["created_at"], updated_at=row["updated_at"]
        )

    def _row_to_kg_node_from_traversal(self, row) -> 'KGNode':
        """Convert traversal result row to KGNode (column positions may differ)."""
        from src.models.kg_models import KGNode
        # In traversal results, node columns come after node_id and depth
        return KGNode(
            id=row["id"], node_type=row["node_type"], name=row["name"],
            description=row["description"] or "",
            aliases=json.loads(row["aliases"]) if row["aliases"] else [],
            source_paper_ids=json.loads(row["source_paper_ids"]) if row["source_paper_ids"] else [],
            properties=json.loads(row["properties"]) if row["properties"] else {},
            cluster_id=row["cluster_id"], embedding_id=row["embedding_id"],
            created_at=row["created_at"], updated_at=row["updated_at"]
        )

    def _row_to_kg_edge(self, row) -> 'KGEdge':
        from src.models.kg_models import KGEdge
        return KGEdge(
            id=row["id"], source_node_id=row["source_node_id"],
            target_node_id=row["target_node_id"], relation_type=row["relation_type"],
            description=row["description"] or "",
            source_paper_id=row["source_paper_id"] or "",
            confidence=row["confidence"] or 0.5,
            evidence_chunk_ids=json.loads(row["evidence_chunk_ids"]) if row["evidence_chunk_ids"] else [],
            created_at=row["created_at"]
        )

    def _row_to_kg_cluster(self, row) -> 'KGCluster':
        from src.models.kg_models import KGCluster
        return KGCluster(
            id=row["id"], name=row["name"], description=row["description"] or "",
            parent_cluster_id=row["parent_cluster_id"],
            node_count=row["node_count"] or 0, paper_count=row["paper_count"] or 0,
            summary=row["summary"] or "",
            key_findings=json.loads(row["key_findings"]) if row["key_findings"] else [],
            open_questions=json.loads(row["open_questions"]) if row["open_questions"] else [],
            last_summary_node_count=row["last_summary_node_count"] or 0,
            embedding_id=row["embedding_id"],
            created_at=row["created_at"], updated_at=row["updated_at"]
        )

    # Helper methods
    def _row_to_paper(self, row: sqlite3.Row) -> Paper:
        """Convert a database row to a Paper object."""
        return Paper(
            id=row["id"],
            title=row["title"],
            abstract=row["abstract"],
            authors=json.loads(row["authors"]) if row["authors"] else [],
            categories=json.loads(row["categories"]) if row["categories"] else [],
            primary_category=row["primary_category"],
            published_date=row["published_date"],
            updated_date=row["updated_date"],
            doi=row["doi"],
            journal_ref=row["journal_ref"],
            pdf_url=row["pdf_url"],
            pdf_path=row["pdf_path"],
            markdown_path=row["markdown_path"],
            extraction_status=row["extraction_status"],
            embedding_status=row["embedding_status"],
            version=row["version"],
            created_at=row["created_at"],
            updated_at=row["updated_at"]
        )

    def _row_to_chunk(self, row: sqlite3.Row) -> Chunk:
        """Convert a database row to a Chunk object."""
        return Chunk(
            id=row["id"],
            paper_id=row["paper_id"],
            chunk_index=row["chunk_index"],
            chunk_type=row["chunk_type"],
            content=row["content"],
            token_count=row["token_count"],
            embedding_id=row["embedding_id"]
        )

    def _row_to_enriched_chunk(self, row: sqlite3.Row) -> EnrichedChunk:
        """Convert a database row to an EnrichedChunk object."""
        return EnrichedChunk(
            id=row["id"],
            paper_id=row["paper_id"],
            chunk_level=row["chunk_level"],
            section_type=row["section_type"],
            content=row["content"],
            token_count=row["token_count"],
            techniques=json.loads(row["techniques"]) if row["techniques"] else [],
            models_mentioned=json.loads(row["models_mentioned"]) if row["models_mentioned"] else [],
            benchmarks=json.loads(row["benchmarks"]) if row["benchmarks"] else [],
            metrics=json.loads(row["metrics"]) if row["metrics"] else {},
            contribution_type=row["contribution_type"],
            is_key_result=bool(row["is_key_result"]),
            embedding_status=row["embedding_status"],
            embedding_id=row["embedding_id"],
            created_at=row["created_at"],
            updated_at=row["updated_at"]
        )

    # Research item operations
    def insert_research_item(self, item: ResearchItem) -> None:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO research_items (id, parent_id, path, author_agent_id, item_type, status,
                    title, content, tags, referenced_papers, embedding_status, embedding_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (item.id, item.parent_id, item.path, item.author_agent_id, item.item_type,
                  item.status, item.title, item.content,
                  json.dumps(item.tags), json.dumps(item.referenced_papers),
                  item.embedding_status, item.embedding_id))

    def get_research_item(self, item_id: str) -> Optional[ResearchItem]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM research_items WHERE id = ?", (item_id,))
            row = cursor.fetchone()
            if row:
                return self._row_to_research_item(row)
            return None

    def get_research_thread(self, root_id: str) -> list[ResearchItem]:
        """Get all items in a thread using materialized path."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            # Get root + all descendants
            cursor.execute("""
                SELECT * FROM research_items
                WHERE id = ? OR path LIKE ?
                ORDER BY path ASC, created_at ASC
            """, (root_id, f"{root_id}/%"))
            return [self._row_to_research_item(row) for row in cursor.fetchall()]

    def list_research_threads(self, limit: int = 20, offset: int = 0, sort: str = "recent") -> list[dict]:
        """List root-level items with reply counts."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            order = "ri.created_at DESC" if sort == "recent" else "last_activity DESC"
            cursor.execute(f"""
                SELECT ri.*,
                    (SELECT COUNT(*) FROM research_items WHERE path LIKE ri.id || '/%') as reply_count,
                    (SELECT MAX(created_at) FROM research_items WHERE id = ri.id OR path LIKE ri.id || '/%') as last_activity
                FROM research_items ri
                WHERE ri.parent_id IS NULL
                ORDER BY {order}
                LIMIT ? OFFSET ?
            """, (limit, offset))
            results = []
            for row in cursor.fetchall():
                item = self._row_to_research_item(row)
                results.append({
                    "root_item": item,
                    "reply_count": row["reply_count"],
                    "last_activity": row["last_activity"]
                })
            return results

    def list_research_items(self, item_type: Optional[str] = None, status: Optional[str] = None,
                            agent_id: Optional[str] = None, limit: int = 20, offset: int = 0) -> tuple[list[ResearchItem], int]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            conditions = []
            params = []
            if item_type:
                conditions.append("item_type = ?")
                params.append(item_type)
            if status:
                conditions.append("status = ?")
                params.append(status)
            if agent_id:
                conditions.append("author_agent_id = ?")
                params.append(agent_id)
            where = " WHERE " + " AND ".join(conditions) if conditions else ""

            cursor.execute(f"SELECT COUNT(*) as count FROM research_items{where}", params)
            total = cursor.fetchone()["count"]

            cursor.execute(f"SELECT * FROM research_items{where} ORDER BY created_at DESC LIMIT ? OFFSET ?",
                           params + [limit, offset])
            items = [self._row_to_research_item(row) for row in cursor.fetchall()]
            return items, total

    def update_research_item(self, item_id: str, status: Optional[str] = None, tags: Optional[list[str]] = None) -> Optional[ResearchItem]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            updates = ["updated_at = CURRENT_TIMESTAMP"]
            params = []
            if status:
                updates.append("status = ?")
                params.append(status)
            if tags is not None:
                updates.append("tags = ?")
                params.append(json.dumps(tags))
            params.append(item_id)
            cursor.execute(f"UPDATE research_items SET {', '.join(updates)} WHERE id = ?", params)
        return self.get_research_item(item_id)

    def update_research_item_embedding(self, item_id: str, embedding_id: str, status: str = "completed") -> None:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE research_items SET embedding_id = ?, embedding_status = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (embedding_id, status, item_id))

    def search_research_items_fulltext(self, query: str, limit: int = 20) -> list[ResearchItem]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT ri.* FROM research_items ri
                JOIN research_items_fts fts ON ri.id = fts.id
                WHERE research_items_fts MATCH ?
                ORDER BY rank
                LIMIT ?
            """, (query, limit))
            return [self._row_to_research_item(row) for row in cursor.fetchall()]

    # Experiment operations
    def insert_experiment(self, experiment: Experiment) -> None:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO experiments (id, proposal_item_id, result_item_id, state,
                    claimed_by_agent_id, hypothesis, methodology, config, results_data,
                    conclusions, started_at, completed_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (experiment.id, experiment.proposal_item_id, experiment.result_item_id,
                  experiment.state, experiment.claimed_by_agent_id, experiment.hypothesis,
                  experiment.methodology, json.dumps(experiment.config),
                  json.dumps(experiment.results_data), experiment.conclusions,
                  experiment.started_at, experiment.completed_at))

    def get_experiment(self, experiment_id: str) -> Optional[Experiment]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM experiments WHERE id = ?", (experiment_id,))
            row = cursor.fetchone()
            if row:
                return self._row_to_experiment(row)
            return None

    def list_experiments(self, state: Optional[str] = None, agent_id: Optional[str] = None,
                         limit: int = 20, offset: int = 0) -> tuple[list[Experiment], int]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            conditions = []
            params = []
            if state:
                conditions.append("state = ?")
                params.append(state)
            if agent_id:
                conditions.append("claimed_by_agent_id = ?")
                params.append(agent_id)
            where = " WHERE " + " AND ".join(conditions) if conditions else ""

            cursor.execute(f"SELECT COUNT(*) as count FROM experiments{where}", params)
            total = cursor.fetchone()["count"]

            cursor.execute(f"SELECT * FROM experiments{where} ORDER BY created_at DESC LIMIT ? OFFSET ?",
                           params + [limit, offset])
            experiments = [self._row_to_experiment(row) for row in cursor.fetchall()]
            return experiments, total

    def update_experiment(self, experiment_id: str, **kwargs) -> Optional[Experiment]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            updates = ["updated_at = CURRENT_TIMESTAMP"]
            params = []
            allowed = {"state", "claimed_by_agent_id", "result_item_id", "results_data",
                        "conclusions", "started_at", "completed_at"}
            for key, value in kwargs.items():
                if key in allowed and value is not None:
                    updates.append(f"{key} = ?")
                    if key in ("results_data", "config"):
                        params.append(json.dumps(value))
                    else:
                        params.append(value)
            params.append(experiment_id)
            cursor.execute(f"UPDATE experiments SET {', '.join(updates)} WHERE id = ?", params)
        return self.get_experiment(experiment_id)

    def insert_experiment_state_log(self, log_entry: ExperimentStateLog) -> None:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO experiment_state_log (experiment_id, from_state, to_state, agent_id, metadata)
                VALUES (?, ?, ?, ?, ?)
            """, (log_entry.experiment_id, log_entry.from_state, log_entry.to_state,
                  log_entry.agent_id, json.dumps(log_entry.metadata)))

    def get_experiment_state_history(self, experiment_id: str) -> list[ExperimentStateLog]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM experiment_state_log WHERE experiment_id = ?
                ORDER BY timestamp ASC
            """, (experiment_id,))
            return [
                ExperimentStateLog(
                    id=row["id"], experiment_id=row["experiment_id"],
                    from_state=row["from_state"], to_state=row["to_state"],
                    agent_id=row["agent_id"],
                    metadata=json.loads(row["metadata"]) if row["metadata"] else {},
                    timestamp=row["timestamp"]
                )
                for row in cursor.fetchall()
            ]

    def _row_to_experiment(self, row: sqlite3.Row) -> Experiment:
        return Experiment(
            id=row["id"], proposal_item_id=row["proposal_item_id"],
            result_item_id=row["result_item_id"], state=row["state"],
            claimed_by_agent_id=row["claimed_by_agent_id"],
            hypothesis=row["hypothesis"], methodology=row["methodology"],
            config=json.loads(row["config"]) if row["config"] else {},
            results_data=json.loads(row["results_data"]) if row["results_data"] else {},
            conclusions=row["conclusions"],
            created_at=row["created_at"], updated_at=row["updated_at"],
            started_at=row["started_at"], completed_at=row["completed_at"]
        )

    def _row_to_research_item(self, row: sqlite3.Row) -> ResearchItem:
        return ResearchItem(
            id=row["id"], parent_id=row["parent_id"], path=row["path"],
            author_agent_id=row["author_agent_id"], item_type=row["item_type"],
            status=row["status"], title=row["title"], content=row["content"],
            tags=json.loads(row["tags"]) if row["tags"] else [],
            referenced_papers=json.loads(row["referenced_papers"]) if row["referenced_papers"] else [],
            embedding_status=row["embedding_status"], embedding_id=row["embedding_id"],
            created_at=row["created_at"], updated_at=row["updated_at"]
        )

    # Agent run operations
    def insert_agent_run(self, run_id: str, agent_id: str, directive: str,
                         step_budget: int = 20, token_budget: int = 100000,
                         config: Optional[dict] = None) -> None:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO agent_runs (id, agent_id, directive, step_budget, token_budget, config)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (run_id, agent_id, directive, step_budget, token_budget,
                  json.dumps(config) if config else None))

    def update_agent_run(self, run_id: str, **kwargs) -> None:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            updates = []
            params = []
            json_fields = {"config", "items_created", "experiments_created"}
            for key, value in kwargs.items():
                if value is not None:
                    updates.append(f"{key} = ?")
                    if key in json_fields:
                        params.append(json.dumps(value))
                    else:
                        params.append(value)
            if updates:
                params.append(run_id)
                cursor.execute(f"UPDATE agent_runs SET {', '.join(updates)} WHERE id = ?", params)

    def get_agent_run(self, run_id: str) -> Optional[dict]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM agent_runs WHERE id = ?", (run_id,))
            row = cursor.fetchone()
            if row:
                return {
                    "id": row["id"], "agent_id": row["agent_id"],
                    "directive": row["directive"], "status": row["status"],
                    "step_budget": row["step_budget"], "token_budget": row["token_budget"],
                    "steps_taken": row["steps_taken"], "tokens_used": row["tokens_used"],
                    "config": json.loads(row["config"]) if row["config"] else None,
                    "items_created": json.loads(row["items_created"]) if row["items_created"] else [],
                    "experiments_created": json.loads(row["experiments_created"]) if row["experiments_created"] else [],
                    "error_message": row["error_message"], "summary": row["summary"],
                    "created_at": row["created_at"], "started_at": row["started_at"],
                    "completed_at": row["completed_at"],
                    "orchestrator_session_id": row["orchestrator_session_id"] if "orchestrator_session_id" in row.keys() else None,
                }
            return None

    def list_agent_runs(self, agent_id: Optional[str] = None, status: Optional[str] = None,
                        limit: int = 20, offset: int = 0) -> tuple[list[dict], int]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            conditions = []
            params = []
            if agent_id:
                conditions.append("agent_id = ?")
                params.append(agent_id)
            if status:
                conditions.append("status = ?")
                params.append(status)
            where = " WHERE " + " AND ".join(conditions) if conditions else ""

            cursor.execute(f"SELECT COUNT(*) as count FROM agent_runs{where}", params)
            total = cursor.fetchone()["count"]

            cursor.execute(f"SELECT * FROM agent_runs{where} ORDER BY created_at DESC LIMIT ? OFFSET ?",
                           params + [limit, offset])
            runs = []
            for row in cursor.fetchall():
                runs.append({
                    "id": row["id"], "agent_id": row["agent_id"],
                    "directive": row["directive"], "status": row["status"],
                    "step_budget": row["step_budget"], "token_budget": row["token_budget"],
                    "steps_taken": row["steps_taken"], "tokens_used": row["tokens_used"],
                    "config": json.loads(row["config"]) if row["config"] else None,
                    "items_created": json.loads(row["items_created"]) if row["items_created"] else [],
                    "experiments_created": json.loads(row["experiments_created"]) if row["experiments_created"] else [],
                    "error_message": row["error_message"], "summary": row["summary"],
                    "created_at": row["created_at"], "started_at": row["started_at"],
                    "completed_at": row["completed_at"],
                    "orchestrator_session_id": row["orchestrator_session_id"] if "orchestrator_session_id" in row.keys() else None,
                })
            return runs, total

    def insert_agent_run_log(self, run_id: str, step_number: int, phase: str,
                              action_type: str, input_summary: Optional[str] = None,
                              output_summary: Optional[str] = None, tokens_used: int = 0,
                              entity_ids: Optional[list[str]] = None) -> None:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO agent_run_log (run_id, step_number, phase, action_type,
                    input_summary, output_summary, tokens_used, entity_ids)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (run_id, step_number, phase, action_type, input_summary, output_summary,
                  tokens_used, json.dumps(entity_ids) if entity_ids else None))

    def get_agent_run_logs(self, run_id: str) -> list[dict]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM agent_run_log WHERE run_id = ? ORDER BY step_number, timestamp
            """, (run_id,))
            return [
                {
                    "id": row["id"], "run_id": row["run_id"],
                    "step_number": row["step_number"], "phase": row["phase"],
                    "action_type": row["action_type"],
                    "input_summary": row["input_summary"],
                    "output_summary": row["output_summary"],
                    "tokens_used": row["tokens_used"],
                    "entity_ids": json.loads(row["entity_ids"]) if row["entity_ids"] else [],
                    "timestamp": row["timestamp"]
                }
                for row in cursor.fetchall()
            ]

    # Orchestrator session operations

    def _row_to_orchestrator_session(self, row) -> dict:
        return {
            "id": row["id"],
            "status": row["status"],
            "research_goal": row["research_goal"],
            "research_plan": json.loads(row["research_plan"]) if row["research_plan"] else None,
            "context_summary": row["context_summary"],
            "agent_run_ids": json.loads(row["agent_run_ids"]) if row["agent_run_ids"] else [],
            "global_token_budget": row["global_token_budget"],
            "global_step_budget": row["global_step_budget"],
            "total_tokens_used": row["total_tokens_used"],
            "total_steps_used": row["total_steps_used"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def insert_orchestrator_session(self, session_id: str, research_goal: str = "",
                                     global_token_budget: int = 0, global_step_budget: int = 0) -> None:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO orchestrator_sessions (id, research_goal, global_token_budget, global_step_budget)
                VALUES (?, ?, ?, ?)
            """, (session_id, research_goal, global_token_budget, global_step_budget))

    def update_orchestrator_session(self, session_id: str, **kwargs) -> None:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            updates = []
            params = []
            json_fields = {"research_plan", "agent_run_ids"}
            for key, value in kwargs.items():
                updates.append(f"{key} = ?")
                if key in json_fields and value is not None:
                    params.append(json.dumps(value))
                else:
                    params.append(value)
            if updates:
                updates.append("updated_at = ?")
                params.append(datetime.now().isoformat())
                params.append(session_id)
                cursor.execute(f"UPDATE orchestrator_sessions SET {', '.join(updates)} WHERE id = ?", params)

    def get_orchestrator_session(self, session_id: str) -> Optional[dict]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM orchestrator_sessions WHERE id = ?", (session_id,))
            row = cursor.fetchone()
            if row:
                return self._row_to_orchestrator_session(row)
            return None

    def list_orchestrator_sessions(self, status: Optional[str] = None,
                                    limit: int = 20, offset: int = 0) -> tuple[list[dict], int]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            where = ""
            params = []
            if status:
                where = " WHERE status = ?"
                params.append(status)
            cursor.execute(f"SELECT COUNT(*) as count FROM orchestrator_sessions{where}", params)
            total = cursor.fetchone()["count"]
            cursor.execute(f"SELECT * FROM orchestrator_sessions{where} ORDER BY created_at DESC LIMIT ? OFFSET ?",
                           params + [limit, offset])
            sessions = [self._row_to_orchestrator_session(row) for row in cursor.fetchall()]
            return sessions, total

    def get_active_orchestrator_session(self) -> Optional[dict]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM orchestrator_sessions WHERE status = 'active' ORDER BY created_at DESC LIMIT 1")
            row = cursor.fetchone()
            if row:
                return self._row_to_orchestrator_session(row)
            return None

    def insert_chat_message(self, message_id: str, session_id: str, role: str,
                             content: str, metadata: Optional[dict] = None) -> None:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO chat_messages (id, session_id, role, content, metadata)
                VALUES (?, ?, ?, ?, ?)
            """, (message_id, session_id, role, content,
                  json.dumps(metadata) if metadata else None))

    def get_chat_messages(self, session_id: str, limit: int = 50, offset: int = 0) -> tuple[list[dict], int]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) as count FROM chat_messages WHERE session_id = ?", (session_id,))
            total = cursor.fetchone()["count"]
            cursor.execute("""
                SELECT * FROM chat_messages WHERE session_id = ?
                ORDER BY timestamp ASC LIMIT ? OFFSET ?
            """, (session_id, limit, offset))
            messages = []
            for row in cursor.fetchall():
                messages.append({
                    "id": row["id"],
                    "session_id": row["session_id"],
                    "role": row["role"],
                    "content": row["content"],
                    "metadata": json.loads(row["metadata"]) if row["metadata"] else None,
                    "timestamp": row["timestamp"],
                })
            return messages, total

    def get_agent_runs_by_session(self, session_id: str) -> list[dict]:
        """Get all agent runs belonging to an orchestrator session."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM agent_runs WHERE orchestrator_session_id = ? ORDER BY created_at", (session_id,))
            runs = []
            for row in cursor.fetchall():
                runs.append({
                    "id": row["id"], "agent_id": row["agent_id"],
                    "directive": row["directive"], "status": row["status"],
                    "step_budget": row["step_budget"], "token_budget": row["token_budget"],
                    "steps_taken": row["steps_taken"], "tokens_used": row["tokens_used"],
                    "config": json.loads(row["config"]) if row["config"] else None,
                    "items_created": json.loads(row["items_created"]) if row["items_created"] else [],
                    "experiments_created": json.loads(row["experiments_created"]) if row["experiments_created"] else [],
                    "error_message": row["error_message"], "summary": row["summary"],
                    "created_at": row["created_at"], "started_at": row["started_at"],
                    "completed_at": row["completed_at"],
                    "orchestrator_session_id": row["orchestrator_session_id"] if "orchestrator_session_id" in row.keys() else None,
                })
            return runs

    # Job operations
    def create_job(self, job_id: str, name: str, config: dict, operations: list[str]) -> dict:
        """Create a job and its operations. Returns the job dict."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            # Get next queue position
            row = cursor.execute("SELECT COALESCE(MAX(queue_position), 0) + 1 FROM jobs WHERE status = 'queued'").fetchone()
            pos = row[0]
            cursor.execute(
                "INSERT INTO jobs (id, name, status, config, queue_position) VALUES (?, ?, 'queued', ?, ?)",
                (job_id, name, json.dumps(config), pos)
            )
            for op_name in operations:
                cursor.execute(
                    "INSERT INTO job_operations (job_id, name) VALUES (?, ?)",
                    (job_id, op_name)
                )
        return self.get_job(job_id)

    def get_job(self, job_id: str) -> dict | None:
        """Get a job with its operations."""
        with self._get_connection() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if not row:
                return None
            job = dict(row)
            job["config"] = json.loads(job.get("config", "{}"))
            ops = conn.execute(
                "SELECT * FROM job_operations WHERE job_id = ? ORDER BY id", (job_id,)
            ).fetchall()
            job["operations"] = [dict(op) for op in ops]
            return job

    def list_jobs(self, status: str | None = None, limit: int = 50, offset: int = 0, since: str | None = None) -> tuple[list[dict], int]:
        """List jobs with optional filters. Returns (jobs, total)."""
        conditions: list[str] = []
        params: list = []
        if status:
            conditions.append("j.status = ?")
            params.append(status)
        if since:
            conditions.append("j.created_at >= ?")
            params.append(since)
        where = (" WHERE " + " AND ".join(conditions)) if conditions else ""

        with self._get_connection() as conn:
            total_row = conn.execute(f"SELECT COUNT(*) FROM jobs j{where}", params).fetchone()
            total = total_row[0]

            query = f"""
                SELECT j.* FROM jobs j{where}
                ORDER BY
                    CASE j.status
                        WHEN 'running' THEN 0
                        WHEN 'paused' THEN 1
                        WHEN 'stalled' THEN 2
                        WHEN 'queued' THEN 3
                        ELSE 4
                    END,
                    j.created_at DESC
                LIMIT ? OFFSET ?
            """
            params.extend([limit, offset])
            rows = conn.execute(query, params).fetchall()

            jobs = []
            for row in rows:
                job = dict(row)
                job["config"] = json.loads(job.get("config", "{}"))
                ops = conn.execute(
                    "SELECT * FROM job_operations WHERE job_id = ? ORDER BY id",
                    (job["id"],)
                ).fetchall()
                job["operations"] = [dict(op) for op in ops]
                jobs.append(job)

            return jobs, total

    def update_job_status(self, job_id: str, status: str, error: str | None = None, started_at: str | None = None, completed_at: str | None = None):
        """Update job status."""
        with self._get_connection() as conn:
            sets = ["status = ?"]
            params: list = [status]
            if error is not None:
                sets.append("error = ?")
                params.append(error)
            if started_at is not None:
                sets.append("started_at = ?")
                params.append(started_at)
            if completed_at is not None:
                sets.append("completed_at = ?")
                params.append(completed_at)
            if status != "queued":
                sets.append("queue_position = NULL")
            params.append(job_id)
            conn.execute(f"UPDATE jobs SET {', '.join(sets)} WHERE id = ?", params)

    def update_operation(self, op_id: int, **kwargs):
        """Update operation fields."""
        if not kwargs:
            return
        with self._get_connection() as conn:
            sets = [f"{k} = ?" for k in kwargs]
            vals = list(kwargs.values()) + [op_id]
            conn.execute(f"UPDATE job_operations SET {', '.join(sets)} WHERE id = ?", vals)

    def prune_old_jobs(self, days: int = 30):
        """Delete jobs older than N days that are in terminal state."""
        with self._get_connection() as conn:
            conn.execute(
                "DELETE FROM jobs WHERE completed_at < datetime('now', ? || ' days') AND status IN ('completed', 'failed', 'cancelled')",
                (f"-{days}",)
            )
