import lancedb
from lancedb.pydantic import LanceModel, Vector
from typing import Optional
from pathlib import Path
from datetime import datetime
import numpy as np
import json

from config.settings import settings


class PaperChunk(LanceModel):
    """LanceDB model for paper chunks with embeddings (legacy v1)."""
    id: str  # chunk identifier: "{paper_id}_{chunk_index}"
    paper_id: str
    chunk_index: int
    chunk_type: str  # 'abstract', 'introduction', 'method', 'results', 'conclusion', 'paragraph'
    content: str
    title: str  # paper title for context
    authors: str  # comma-separated authors
    primary_category: str
    published_date: str
    vector: Vector(settings.embedding_dimension)


class EnrichedPaperChunk(LanceModel):
    """
    LanceDB model for enriched paper chunks with entity metadata (v2).

    Supports hierarchical levels: summary, section, atomic
    Includes extracted entities for advanced filtering.
    """
    id: str  # chunk identifier: "{paper_id}_{chunk_level}_{index}"
    paper_id: str
    chunk_level: str  # 'summary', 'section', 'atomic'
    section_type: str  # 'abstract', 'introduction', 'methodology', etc.
    content: str

    # Paper metadata for context
    title: str
    authors: str
    primary_category: str
    published_date: str

    # Extracted entities (stored as JSON strings for LanceDB compatibility)
    techniques: str  # JSON array: ["MoE", "attention"]
    models_mentioned: str  # JSON array: ["DeltaNet", "BERT"]
    benchmarks: str  # JSON array: ["GLUE", "MMLU"]
    metrics: str  # JSON object: {"accuracy": 85.3}

    # Importance classification
    contribution_type: str  # 'core', 'comparison', 'baseline', 'citation'
    is_key_result: bool

    # Embedding
    vector: Vector(settings.embedding_dimension)


class ResearchItemVector(LanceModel):
    """LanceDB model for research room item embeddings."""
    id: str
    content: str
    item_type: str
    author_agent_id: str
    tags: str  # JSON array
    status: str
    created_at: str
    vector: Vector(settings.embedding_dimension)


class KGNodeVector(LanceModel):
    """LanceDB model for KG node embeddings."""
    id: str
    node_type: str
    name: str
    description: str
    source_paper_ids: str  # JSON
    cluster_id: str
    vector: Vector(settings.embedding_dimension)


class KGClusterVector(LanceModel):
    """LanceDB model for KG cluster embeddings."""
    id: str
    name: str
    summary: str
    parent_cluster_id: str
    vector: Vector(settings.embedding_dimension)


class VectorStore:
    """LanceDB vector store for semantic search."""

    TABLE_NAME = "paper_chunks"
    TABLE_NAME_V2 = "enriched_paper_chunks"
    TABLE_NAME_RESEARCH = "research_item_vectors"
    TABLE_NAME_KG_NODES = "kg_node_vectors"
    TABLE_NAME_KG_CLUSTERS = "kg_cluster_vectors"

    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = db_path or settings.lancedb_path
        self.db = lancedb.connect(str(self.db_path))
        self._init_table()
        self._init_enriched_table()
        self._init_research_table()
        self._init_kg_node_table()
        self._init_kg_cluster_table()

    def _init_table(self):
        """Initialize the paper chunks table if it doesn't exist (legacy v1)."""
        if self.TABLE_NAME not in self.db.table_names():
            self.db.create_table(self.TABLE_NAME, schema=PaperChunk)
            self.table = self.db.open_table(self.TABLE_NAME)
            # Create indexes after table creation
            try:
                self.table.create_index(
                    metric="cosine",
                    num_partitions=256,
                    num_sub_vectors=96
                )
            except Exception:
                # Index creation may fail on empty table, that's OK
                pass
        else:
            self.table = self.db.open_table(self.TABLE_NAME)

    def _init_enriched_table(self):
        """Initialize the enriched paper chunks table (v2)."""
        if self.TABLE_NAME_V2 not in self.db.table_names():
            self.db.create_table(self.TABLE_NAME_V2, schema=EnrichedPaperChunk)
            self.enriched_table = self.db.open_table(self.TABLE_NAME_V2)
            # Create indexes after table creation
            try:
                self.enriched_table.create_index(
                    metric="cosine",
                    num_partitions=256,
                    num_sub_vectors=96
                )
            except Exception:
                # Index creation may fail on empty table, that's OK
                pass
        else:
            self.enriched_table = self.db.open_table(self.TABLE_NAME_V2)

    def _init_research_table(self):
        """Initialize the research item vectors table."""
        if self.TABLE_NAME_RESEARCH not in self.db.table_names():
            self.db.create_table(self.TABLE_NAME_RESEARCH, schema=ResearchItemVector)
            self.research_table = self.db.open_table(self.TABLE_NAME_RESEARCH)
            try:
                self.research_table.create_index(metric="cosine", num_partitions=256, num_sub_vectors=96)
            except Exception:
                pass
        else:
            self.research_table = self.db.open_table(self.TABLE_NAME_RESEARCH)

    def add_chunks(
        self,
        chunks: list[dict],
        embeddings: np.ndarray,
        paper_metadata: dict
    ) -> list[str]:
        """
        Add chunks with their embeddings to the store.

        Args:
            chunks: List of chunk dicts with 'content', 'chunk_type', 'chunk_index'
            embeddings: Numpy array of embeddings (n_chunks, embedding_dim)
            paper_metadata: Dict with 'id', 'title', 'authors', 'primary_category', 'published_date'

        Returns:
            List of generated chunk IDs
        """
        records = []
        chunk_ids = []

        for i, (chunk, embedding) in enumerate(zip(chunks, embeddings)):
            chunk_id = f"{paper_metadata['id']}_{chunk.get('chunk_index', i)}"
            chunk_ids.append(chunk_id)

            record = PaperChunk(
                id=chunk_id,
                paper_id=paper_metadata["id"],
                chunk_index=chunk.get("chunk_index", i),
                chunk_type=chunk.get("chunk_type", "paragraph"),
                content=chunk["content"],
                title=paper_metadata.get("title", ""),
                authors=", ".join(paper_metadata.get("authors", [])),
                primary_category=paper_metadata.get("primary_category", ""),
                published_date=paper_metadata.get("published_date", ""),
                vector=embedding.tolist()
            )
            records.append(record.model_dump())

        if records:
            self.table.add(records)

        return chunk_ids

    def search(
        self,
        query_embedding: np.ndarray,
        limit: int = 10,
        categories: Optional[list[str]] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        paper_ids: Optional[list[str]] = None
    ) -> list[dict]:
        """
        Semantic search for similar chunks.

        Args:
            query_embedding: Query vector
            limit: Maximum results to return
            categories: Filter by primary categories
            date_from: Filter papers published after this date
            date_to: Filter papers published before this date
            paper_ids: Filter to specific papers

        Returns:
            List of dicts with chunk info and similarity score
        """
        query = self.table.search(query_embedding.tolist())

        # Build filter string
        filters = []
        if categories:
            cat_filter = " OR ".join([f"primary_category = '{c}'" for c in categories])
            filters.append(f"({cat_filter})")
        if date_from:
            filters.append(f"published_date >= '{date_from}'")
        if date_to:
            filters.append(f"published_date <= '{date_to}'")
        if paper_ids:
            ids_filter = " OR ".join([f"paper_id = '{pid}'" for pid in paper_ids])
            filters.append(f"({ids_filter})")

        if filters:
            query = query.where(" AND ".join(filters))

        results = query.limit(limit).to_pandas()

        return [
            {
                "id": row["id"],
                "paper_id": row["paper_id"],
                "chunk_index": row["chunk_index"],
                "chunk_type": row["chunk_type"],
                "content": row["content"],
                "title": row["title"],
                "authors": row["authors"],
                "primary_category": row["primary_category"],
                "published_date": row["published_date"],
                "score": float(row["_distance"]) if "_distance" in row else 0.0
            }
            for _, row in results.iterrows()
        ]

    def search_hybrid(
        self,
        query_embedding: np.ndarray,
        query_text: str,
        limit: int = 10,
        vector_weight: float = 0.7
    ) -> list[dict]:
        """
        Hybrid search combining vector similarity and full-text search.

        Args:
            query_embedding: Query vector for semantic search
            query_text: Query text for full-text search
            limit: Maximum results
            vector_weight: Weight for vector search (1-weight for FTS)

        Returns:
            List of results with combined scores
        """
        # LanceDB supports hybrid search with reranking
        try:
            results = (
                self.table.search(query_embedding.tolist(), query_type="hybrid")
                .limit(limit)
                .to_pandas()
            )
        except Exception:
            # Fallback to vector-only search if hybrid not available
            results = (
                self.table.search(query_embedding.tolist())
                .limit(limit)
                .to_pandas()
            )

        return [
            {
                "id": row["id"],
                "paper_id": row["paper_id"],
                "chunk_index": row["chunk_index"],
                "chunk_type": row["chunk_type"],
                "content": row["content"],
                "title": row["title"],
                "authors": row["authors"],
                "primary_category": row["primary_category"],
                "published_date": row["published_date"],
                "score": float(row.get("_distance", row.get("_relevance_score", 0.0)))
            }
            for _, row in results.iterrows()
        ]

    def find_similar_to_paper(
        self,
        paper_id: str,
        limit: int = 10,
        exclude_same_paper: bool = True
    ) -> list[dict]:
        """
        Find papers similar to a given paper by averaging its chunk embeddings.

        Args:
            paper_id: Source paper ID
            limit: Number of similar papers to return
            exclude_same_paper: Whether to exclude chunks from the same paper

        Returns:
            List of similar chunks/papers
        """
        # Get all chunks for the paper
        paper_chunks = self.table.search().where(f"paper_id = '{paper_id}'").limit(100).to_pandas()

        if paper_chunks.empty:
            return []

        # Average the embeddings
        vectors = np.array([v for v in paper_chunks["vector"].values])
        avg_embedding = vectors.mean(axis=0)

        # Search for similar
        query = self.table.search(avg_embedding.tolist())

        if exclude_same_paper:
            query = query.where(f"paper_id != '{paper_id}'")

        results = query.limit(limit).to_pandas()

        # Group by paper_id to return unique papers
        seen_papers = set()
        unique_results = []
        for _, row in results.iterrows():
            if row["paper_id"] not in seen_papers:
                seen_papers.add(row["paper_id"])
                unique_results.append({
                    "id": row["id"],
                    "paper_id": row["paper_id"],
                    "title": row["title"],
                    "authors": row["authors"],
                    "primary_category": row["primary_category"],
                    "published_date": row["published_date"],
                    "score": float(row["_distance"]) if "_distance" in row else 0.0
                })

        return unique_results[:limit]

    def get_chunks_by_paper(self, paper_id: str) -> list[dict]:
        """Get all chunks for a specific paper."""
        results = (
            self.table.search()
            .where(f"paper_id = '{paper_id}'")
            .limit(1000)
            .to_pandas()
        )

        return [
            {
                "id": row["id"],
                "paper_id": row["paper_id"],
                "chunk_index": row["chunk_index"],
                "chunk_type": row["chunk_type"],
                "content": row["content"]
            }
            for _, row in results.sort_values("chunk_index").iterrows()
        ]

    def delete_paper_chunks(self, paper_id: str) -> int:
        """Delete all chunks for a paper. Returns number of deleted chunks."""
        # LanceDB delete by filter
        try:
            self.table.delete(f"paper_id = '{paper_id}'")
            return 1  # LanceDB doesn't return count
        except Exception:
            return 0

    def count_chunks(self, paper_id: Optional[str] = None) -> int:
        """Count chunks, optionally filtered by paper."""
        if paper_id:
            results = self.table.search().where(f"paper_id = '{paper_id}'").limit(10000).to_pandas()
            return len(results)
        return self.table.count_rows()

    def get_stats(self) -> dict:
        """Get vector store statistics."""
        total_chunks = self.table.count_rows()

        # Sample to get category distribution
        sample = self.table.search().limit(10000).to_pandas()

        stats = {
            "total_chunks": total_chunks,
            "unique_papers": sample["paper_id"].nunique() if not sample.empty else 0,
            "by_category": sample["primary_category"].value_counts().to_dict() if not sample.empty else {},
            "by_chunk_type": sample["chunk_type"].value_counts().to_dict() if not sample.empty else {}
        }

        # Add enriched chunks stats
        try:
            enriched_total = self.enriched_table.count_rows()
            enriched_sample = self.enriched_table.search().limit(10000).to_pandas()

            stats["enriched_chunks"] = {
                "total": enriched_total,
                "unique_papers": enriched_sample["paper_id"].nunique() if not enriched_sample.empty else 0,
                "by_level": enriched_sample["chunk_level"].value_counts().to_dict() if not enriched_sample.empty else {},
                "by_contribution_type": enriched_sample["contribution_type"].value_counts().to_dict() if not enriched_sample.empty else {},
                "key_results": int(enriched_sample["is_key_result"].sum()) if not enriched_sample.empty else 0
            }
        except Exception:
            stats["enriched_chunks"] = {"total": 0}

        return stats

    # ======================================
    # Enriched Chunks Methods (v2)
    # ======================================

    def add_enriched_chunks(
        self,
        chunks: list[dict],
        embeddings: np.ndarray,
        paper_metadata: dict
    ) -> list[str]:
        """
        Add enriched chunks with their embeddings to the store.

        Args:
            chunks: List of EnrichedChunk-like dicts with entity metadata
            embeddings: Numpy array of embeddings (n_chunks, embedding_dim)
            paper_metadata: Dict with 'id', 'title', 'authors', 'primary_category', 'published_date'

        Returns:
            List of generated chunk IDs
        """
        records = []
        chunk_ids = []

        for i, (chunk, embedding) in enumerate(zip(chunks, embeddings)):
            chunk_id = chunk.get("id", f"{paper_metadata['id']}_{chunk.get('chunk_level', 'section')}_{i}")
            chunk_ids.append(chunk_id)

            record = EnrichedPaperChunk(
                id=chunk_id,
                paper_id=paper_metadata["id"],
                chunk_level=chunk.get("chunk_level", "section"),
                section_type=chunk.get("section_type", ""),
                content=chunk["content"],
                title=paper_metadata.get("title", ""),
                authors=", ".join(paper_metadata.get("authors", [])) if isinstance(paper_metadata.get("authors"), list) else paper_metadata.get("authors", ""),
                primary_category=paper_metadata.get("primary_category", ""),
                published_date=paper_metadata.get("published_date", ""),
                techniques=json.dumps(chunk.get("techniques", [])),
                models_mentioned=json.dumps(chunk.get("models_mentioned", [])),
                benchmarks=json.dumps(chunk.get("benchmarks", [])),
                metrics=json.dumps(chunk.get("metrics", {})),
                contribution_type=chunk.get("contribution_type", "citation"),
                is_key_result=chunk.get("is_key_result", False),
                vector=embedding.tolist()
            )
            records.append(record.model_dump())

        if records:
            self.enriched_table.add(records)

        return chunk_ids

    def search_enriched(
        self,
        query_embedding: np.ndarray,
        limit: int = 10,
        chunk_levels: Optional[list[str]] = None,
        contribution_types: Optional[list[str]] = None,
        key_results_only: bool = False,
        models: Optional[list[str]] = None,
        benchmarks: Optional[list[str]] = None,
        techniques: Optional[list[str]] = None,
        categories: Optional[list[str]] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None
    ) -> list[dict]:
        """
        Advanced semantic search on enriched chunks with metadata filtering.

        Args:
            query_embedding: Query vector
            limit: Maximum results
            chunk_levels: Filter by chunk level ('summary', 'section', 'atomic')
            contribution_types: Filter by contribution type ('core', 'comparison', etc.)
            key_results_only: Only return key results
            models: Filter by mentioned models (e.g., ["DeltaNet", "BERT"])
            benchmarks: Filter by mentioned benchmarks (e.g., ["GLUE", "MMLU"])
            techniques: Filter by mentioned techniques
            categories: Filter by paper categories
            date_from: Filter papers published after this date
            date_to: Filter papers published before this date

        Returns:
            List of dicts with chunk info, entities, and similarity score
        """
        query = self.enriched_table.search(query_embedding.tolist())

        # Build filter string
        filters = []

        if chunk_levels:
            level_filter = " OR ".join([f"chunk_level = '{l}'" for l in chunk_levels])
            filters.append(f"({level_filter})")

        if contribution_types:
            type_filter = " OR ".join([f"contribution_type = '{t}'" for t in contribution_types])
            filters.append(f"({type_filter})")

        if key_results_only:
            filters.append("is_key_result = true")

        # Note: JSON field filtering in LanceDB requires LIKE patterns
        if models:
            model_filters = []
            for model in models:
                model_filters.append(f"models_mentioned LIKE '%\"{model}\"%'")
            filters.append(f"({' OR '.join(model_filters)})")

        if benchmarks:
            bench_filters = []
            for bench in benchmarks:
                bench_filters.append(f"benchmarks LIKE '%\"{bench}\"%'")
            filters.append(f"({' OR '.join(bench_filters)})")

        if techniques:
            tech_filters = []
            for tech in techniques:
                tech_filters.append(f"techniques LIKE '%\"{tech}\"%'")
            filters.append(f"({' OR '.join(tech_filters)})")

        if categories:
            cat_filter = " OR ".join([f"primary_category = '{c}'" for c in categories])
            filters.append(f"({cat_filter})")

        if date_from:
            filters.append(f"published_date >= '{date_from}'")

        if date_to:
            filters.append(f"published_date <= '{date_to}'")

        if filters:
            query = query.where(" AND ".join(filters))

        results = query.limit(limit).to_pandas()

        return [
            self._enriched_row_to_dict(row)
            for _, row in results.iterrows()
        ]

    def search_by_model(
        self,
        model_name: str,
        query_embedding: Optional[np.ndarray] = None,
        limit: int = 20,
        include_comparisons: bool = True
    ) -> list[dict]:
        """
        Find results for a specific model.

        Args:
            model_name: Model name to search for (e.g., "DeltaNet")
            query_embedding: Optional query for ranking
            limit: Maximum results
            include_comparisons: Include comparison chunks (not just core)

        Returns:
            List of chunks mentioning this model
        """
        contribution_types = ["core", "comparison"] if include_comparisons else ["core"]

        if query_embedding is not None:
            return self.search_enriched(
                query_embedding=query_embedding,
                limit=limit,
                models=[model_name],
                contribution_types=contribution_types
            )
        else:
            # No embedding - just filter
            filters = [f"models_mentioned LIKE '%\"{model_name}\"%'"]
            type_filter = " OR ".join([f"contribution_type = '{t}'" for t in contribution_types])
            filters.append(f"({type_filter})")

            results = (
                self.enriched_table.search()
                .where(" AND ".join(filters))
                .limit(limit)
                .to_pandas()
            )

            return [self._enriched_row_to_dict(row) for _, row in results.iterrows()]

    def search_by_benchmark(
        self,
        benchmark_name: str,
        query_embedding: Optional[np.ndarray] = None,
        limit: int = 20,
        key_results_only: bool = False
    ) -> list[dict]:
        """
        Find results for a specific benchmark.

        Args:
            benchmark_name: Benchmark name (e.g., "GLUE", "ImageNet")
            query_embedding: Optional query for ranking
            limit: Maximum results
            key_results_only: Only return key results

        Returns:
            List of chunks mentioning this benchmark
        """
        if query_embedding is not None:
            return self.search_enriched(
                query_embedding=query_embedding,
                limit=limit,
                benchmarks=[benchmark_name],
                key_results_only=key_results_only
            )
        else:
            filters = [f"benchmarks LIKE '%\"{benchmark_name}\"%'"]
            if key_results_only:
                filters.append("is_key_result = true")

            results = (
                self.enriched_table.search()
                .where(" AND ".join(filters))
                .limit(limit)
                .to_pandas()
            )

            return [self._enriched_row_to_dict(row) for _, row in results.iterrows()]

    def search_innovations(
        self,
        topic_embedding: np.ndarray,
        limit: int = 20,
        days: Optional[int] = None,
        techniques: Optional[list[str]] = None
    ) -> list[dict]:
        """
        Find core innovations on a topic.

        Args:
            topic_embedding: Query embedding for the topic
            limit: Maximum results
            days: Limit to papers from last N days
            techniques: Filter by specific techniques

        Returns:
            List of core contribution chunks
        """
        date_from = None
        if days:
            from datetime import datetime, timedelta
            date_from = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")

        return self.search_enriched(
            query_embedding=topic_embedding,
            limit=limit,
            contribution_types=["core"],
            chunk_levels=["summary", "section"],  # Skip atomic for overview
            techniques=techniques,
            date_from=date_from
        )

    def compare_models(
        self,
        model_names: list[str],
        benchmark_name: Optional[str] = None,
        limit: int = 50
    ) -> list[dict]:
        """
        Get comparison data for multiple models.

        Args:
            model_names: List of models to compare
            benchmark_name: Optional specific benchmark
            limit: Maximum results

        Returns:
            List of chunks with comparison data
        """
        filters = []

        # Must mention at least one of the models
        model_filters = []
        for model in model_names:
            model_filters.append(f"models_mentioned LIKE '%\"{model}\"%'")
        filters.append(f"({' OR '.join(model_filters)})")

        if benchmark_name:
            filters.append(f"benchmarks LIKE '%\"{benchmark_name}\"%'")

        # Prefer key results and comparison chunks
        filters.append("(is_key_result = true OR contribution_type = 'comparison')")

        results = (
            self.enriched_table.search()
            .where(" AND ".join(filters))
            .limit(limit)
            .to_pandas()
        )

        return [self._enriched_row_to_dict(row) for _, row in results.iterrows()]

    def get_enriched_chunks_by_paper(self, paper_id: str) -> list[dict]:
        """Get all enriched chunks for a specific paper."""
        results = (
            self.enriched_table.search()
            .where(f"paper_id = '{paper_id}'")
            .limit(1000)
            .to_pandas()
        )

        return [
            self._enriched_row_to_dict(row)
            for _, row in results.iterrows()
        ]

    def delete_enriched_paper_chunks(self, paper_id: str) -> int:
        """Delete all enriched chunks for a paper."""
        try:
            self.enriched_table.delete(f"paper_id = '{paper_id}'")
            return 1
        except Exception:
            return 0

    def count_enriched_chunks(self, paper_id: Optional[str] = None) -> int:
        """Count enriched chunks, optionally filtered by paper."""
        if paper_id:
            results = self.enriched_table.search().where(f"paper_id = '{paper_id}'").limit(10000).to_pandas()
            return len(results)
        return self.enriched_table.count_rows()

    def _enriched_row_to_dict(self, row) -> dict:
        """Convert a pandas row to a dict with parsed JSON fields."""
        return {
            "id": row["id"],
            "paper_id": row["paper_id"],
            "chunk_level": row["chunk_level"],
            "section_type": row["section_type"],
            "content": row["content"],
            "title": row["title"],
            "authors": row["authors"],
            "primary_category": row["primary_category"],
            "published_date": row["published_date"],
            "techniques": json.loads(row["techniques"]) if row["techniques"] else [],
            "models_mentioned": json.loads(row["models_mentioned"]) if row["models_mentioned"] else [],
            "benchmarks": json.loads(row["benchmarks"]) if row["benchmarks"] else [],
            "metrics": json.loads(row["metrics"]) if row["metrics"] else {},
            "contribution_type": row["contribution_type"],
            "is_key_result": bool(row["is_key_result"]),
            "score": float(row["_distance"]) if "_distance" in row else 0.0
        }

    # ======================================
    # Research Item Methods
    # ======================================

    def search_similar_research_items(self, query_embedding: np.ndarray, limit: int = 5,
                                       item_types: Optional[list[str]] = None,
                                       exclude_status: Optional[str] = "archived") -> list[dict]:
        query = self.research_table.search(query_embedding.tolist())
        filters = []
        if item_types:
            type_filter = " OR ".join([f"item_type = '{t}'" for t in item_types])
            filters.append(f"({type_filter})")
        if exclude_status:
            filters.append(f"status != '{exclude_status}'")
        if filters:
            query = query.where(" AND ".join(filters))
        results = query.limit(limit).to_pandas()
        return [
            {"id": row["id"], "content": row["content"][:200], "item_type": row["item_type"],
             "score": float(row.get("_distance", 0.0)), "created_at": row["created_at"]}
            for _, row in results.iterrows()
        ]

    def add_research_item(self, item_id: str, content: str, item_type: str,
                          author_agent_id: str, tags: list, status: str,
                          created_at: str, embedding: np.ndarray) -> str:
        record = ResearchItemVector(
            id=item_id, content=content, item_type=item_type,
            author_agent_id=author_agent_id, tags=json.dumps(tags),
            status=status, created_at=created_at, vector=embedding.tolist()
        )
        self.research_table.add([record.model_dump()])
        return item_id

    # ======================================
    # KG Node/Cluster Table Init
    # ======================================

    def _init_kg_node_table(self):
        if self.TABLE_NAME_KG_NODES not in self.db.table_names():
            self.db.create_table(self.TABLE_NAME_KG_NODES, schema=KGNodeVector)
            self.kg_node_table = self.db.open_table(self.TABLE_NAME_KG_NODES)
            try:
                self.kg_node_table.create_index(metric="cosine", num_partitions=256, num_sub_vectors=96)
            except Exception:
                pass
        else:
            self.kg_node_table = self.db.open_table(self.TABLE_NAME_KG_NODES)

    def _init_kg_cluster_table(self):
        if self.TABLE_NAME_KG_CLUSTERS not in self.db.table_names():
            self.db.create_table(self.TABLE_NAME_KG_CLUSTERS, schema=KGClusterVector)
            self.kg_cluster_table = self.db.open_table(self.TABLE_NAME_KG_CLUSTERS)
            try:
                self.kg_cluster_table.create_index(metric="cosine", num_partitions=256, num_sub_vectors=96)
            except Exception:
                pass
        else:
            self.kg_cluster_table = self.db.open_table(self.TABLE_NAME_KG_CLUSTERS)

    # ======================================
    # KG Node Vector Methods
    # ======================================

    def add_kg_node(self, node_id: str, node_type: str, name: str, description: str,
                    source_paper_ids: list, cluster_id: str, embedding: np.ndarray) -> str:
        record = KGNodeVector(
            id=node_id, node_type=node_type, name=name, description=description[:500],
            source_paper_ids=json.dumps(source_paper_ids),
            cluster_id=cluster_id or "",
            vector=embedding.tolist()
        )
        self.kg_node_table.add([record.model_dump()])
        return node_id

    def add_kg_nodes_batch(self, records: list[dict]) -> None:
        """Add multiple KG nodes in a single LanceDB insert to avoid compaction spikes."""
        if not records:
            return
        self.kg_node_table.add(records)

    def search_kg_nodes(self, query_embedding: np.ndarray, limit: int = 10,
                         node_types: Optional[list[str]] = None) -> list[dict]:
        query = self.kg_node_table.search(query_embedding.tolist())
        if node_types:
            type_filter = " OR ".join([f"node_type = '{t}'" for t in node_types])
            query = query.where(f"({type_filter})")
        results = query.limit(limit).to_pandas()
        return [
            {"id": row["id"], "node_type": row["node_type"], "name": row["name"],
             "description": row["description"], "cluster_id": row["cluster_id"],
             "score": float(row.get("_distance", 0.0))}
            for _, row in results.iterrows()
        ]

    def get_all_kg_node_vectors(self, limit: int = 50000) -> list[dict]:
        """Get all KG node vectors for clustering."""
        results = self.kg_node_table.search().limit(limit).to_pandas()
        return [
            {"id": row["id"], "node_type": row["node_type"], "name": row["name"],
             "vector": row["vector"]}
            for _, row in results.iterrows()
        ]

    def delete_kg_node(self, node_id: str) -> None:
        try:
            self.kg_node_table.delete(f"id = '{node_id}'")
        except Exception:
            pass

    # ======================================
    # KG Cluster Vector Methods
    # ======================================

    def add_kg_cluster(self, cluster_id: str, name: str, summary: str,
                        parent_cluster_id: str, embedding: np.ndarray) -> str:
        record = KGClusterVector(
            id=cluster_id, name=name, summary=summary[:500],
            parent_cluster_id=parent_cluster_id or "",
            vector=embedding.tolist()
        )
        self.kg_cluster_table.add([record.model_dump()])
        return cluster_id

    def search_kg_clusters(self, query_embedding: np.ndarray, limit: int = 10) -> list[dict]:
        results = self.kg_cluster_table.search(query_embedding.tolist()).limit(limit).to_pandas()
        return [
            {"id": row["id"], "name": row["name"], "summary": row["summary"],
             "parent_cluster_id": row["parent_cluster_id"],
             "score": float(row.get("_distance", 0.0))}
            for _, row in results.iterrows()
        ]
