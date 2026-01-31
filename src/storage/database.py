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
