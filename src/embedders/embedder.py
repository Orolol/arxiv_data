import numpy as np
from typing import Optional, Union
from pathlib import Path
import logging

from config.settings import settings
from src.storage.database import Database, Chunk
from src.storage.vector_store import VectorStore

logger = logging.getLogger(__name__)


class Embedder:
    """
    Embedding generator with configurable model support.

    Supports models from sentence-transformers including:
    - Qwen/Qwen3-Embedding-0.6B (default)
    - BAAI/bge-m3
    - intfloat/e5-large-v2
    - And any other sentence-transformers compatible model
    """

    # Instruction prefixes for different model families
    MODEL_INSTRUCTIONS = {
        "qwen": "Instruct: Retrieve relevant scientific papers\nQuery: ",
        "bge": "Represent this scientific document for retrieval: ",
        "e5": "query: ",
    }

    def __init__(
        self,
        model_name: Optional[str] = None,
        db: Optional[Database] = None,
        vector_store: Optional[VectorStore] = None
    ):
        self.model_name = model_name or settings.embedding_model
        self.db = db or Database()
        self.vector_store = vector_store or VectorStore()
        self._model = None
        self._instruction_prefix = self._get_instruction_prefix()

    def _get_instruction_prefix(self) -> str:
        """Get appropriate instruction prefix for the model."""
        model_lower = self.model_name.lower()

        if "qwen" in model_lower:
            return self.MODEL_INSTRUCTIONS["qwen"]
        elif "bge" in model_lower:
            return self.MODEL_INSTRUCTIONS["bge"]
        elif "e5" in model_lower:
            return self.MODEL_INSTRUCTIONS["e5"]

        return ""

    def _get_model(self):
        """Lazy load the embedding model."""
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer

                logger.info(f"Loading embedding model: {self.model_name}")
                self._model = SentenceTransformer(
                    self.model_name,
                    trust_remote_code=True
                )
                logger.info(f"Model loaded. Embedding dimension: {self._model.get_sentence_embedding_dimension()}")

            except ImportError as e:
                raise ImportError(
                    "sentence-transformers is required. "
                    "Install with: pip install sentence-transformers"
                ) from e

        return self._model

    def embed_texts(
        self,
        texts: list[str],
        is_query: bool = False,
        batch_size: Optional[int] = None,
        show_progress: bool = False
    ) -> np.ndarray:
        """
        Generate embeddings for a list of texts.

        Args:
            texts: List of texts to embed
            is_query: Whether these are query texts (applies instruction prefix)
            batch_size: Batch size for encoding
            show_progress: Whether to show progress bar

        Returns:
            Numpy array of embeddings (n_texts, embedding_dim)
        """
        model = self._get_model()
        batch_size = batch_size or settings.embedding_batch_size

        # Apply instruction prefix for queries
        if is_query and self._instruction_prefix:
            texts = [self._instruction_prefix + t for t in texts]

        embeddings = model.encode(
            texts,
            batch_size=batch_size,
            show_progress_bar=show_progress,
            normalize_embeddings=True
        )

        return np.array(embeddings)

    def embed_query(self, query: str) -> np.ndarray:
        """
        Generate embedding for a single query.

        Args:
            query: Query text

        Returns:
            Embedding vector
        """
        return self.embed_texts([query], is_query=True)[0]

    def embed_chunks(
        self,
        chunks: list[Chunk],
        batch_size: Optional[int] = None,
        show_progress: bool = False
    ) -> np.ndarray:
        """
        Generate embeddings for chunks.

        Args:
            chunks: List of Chunk objects
            batch_size: Batch size
            show_progress: Show progress bar

        Returns:
            Numpy array of embeddings
        """
        texts = [chunk.content for chunk in chunks]
        return self.embed_texts(
            texts,
            is_query=False,
            batch_size=batch_size,
            show_progress=show_progress
        )

    def process_paper(
        self,
        paper_id: str,
        chunks: Optional[list[Chunk]] = None
    ) -> bool:
        """
        Generate embeddings for a paper's chunks and store in vector DB.

        Args:
            paper_id: arXiv paper ID
            chunks: Optional pre-loaded chunks

        Returns:
            True if successful
        """
        paper = self.db.get_paper(paper_id)
        if not paper:
            logger.error(f"Paper not found: {paper_id}")
            return False

        # Get chunks if not provided
        if chunks is None:
            chunks = self.db.get_chunks_by_paper(paper_id)

        if not chunks:
            logger.warning(f"No chunks found for paper: {paper_id}")
            return False

        try:
            # Generate embeddings
            embeddings = self.embed_chunks(chunks)

            # Prepare chunk data for vector store
            chunk_data = [
                {
                    "content": chunk.content,
                    "chunk_type": chunk.chunk_type,
                    "chunk_index": chunk.chunk_index
                }
                for chunk in chunks
            ]

            # Paper metadata
            paper_metadata = {
                "id": paper.id,
                "title": paper.title,
                "authors": paper.authors,
                "primary_category": paper.primary_category,
                "published_date": paper.published_date
            }

            # Add to vector store
            chunk_ids = self.vector_store.add_chunks(
                chunk_data,
                embeddings,
                paper_metadata
            )

            # Update embedding IDs in database
            for chunk, chunk_id in zip(chunks, chunk_ids):
                if chunk.id:
                    self.db.update_chunk_embedding_id(chunk.id, chunk_id)

            # Update paper status
            self.db.update_embedding_status(paper_id, "completed")

            return True

        except Exception as e:
            logger.error(f"Failed to embed paper {paper_id}: {e}")
            self.db.update_embedding_status(paper_id, "failed")
            return False

    def batch_process(
        self,
        paper_ids: list[str],
        progress_callback: Optional[callable] = None
    ) -> dict:
        """
        Process multiple papers.

        Args:
            paper_ids: List of paper IDs
            progress_callback: Optional callback(paper_id, status)

        Returns:
            Stats dict
        """
        stats = {"success": 0, "failed": 0, "skipped": 0}

        for paper_id in paper_ids:
            paper = self.db.get_paper(paper_id)

            if not paper:
                stats["skipped"] += 1
                continue

            if paper.embedding_status == "completed":
                stats["skipped"] += 1
                continue

            if paper.extraction_status != "completed":
                stats["skipped"] += 1
                continue

            success = self.process_paper(paper_id)

            if success:
                stats["success"] += 1
                if progress_callback:
                    progress_callback(paper_id, "completed")
            else:
                stats["failed"] += 1
                if progress_callback:
                    progress_callback(paper_id, "failed")

        return stats

    def search(
        self,
        query: str,
        limit: int = 10,
        categories: Optional[list[str]] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        paper_ids: Optional[list[str]] = None
    ) -> list[dict]:
        """
        Semantic search for papers.

        Args:
            query: Search query
            limit: Maximum results
            categories: Filter by categories
            date_from: Filter by start date
            date_to: Filter by end date
            paper_ids: Filter to specific papers

        Returns:
            List of search results with scores
        """
        query_embedding = self.embed_query(query)

        results = self.vector_store.search(
            query_embedding,
            limit=limit,
            categories=categories,
            date_from=date_from,
            date_to=date_to,
            paper_ids=paper_ids
        )

        return results

    def search_hybrid(
        self,
        query: str,
        limit: int = 10,
        vector_weight: float = 0.7
    ) -> list[dict]:
        """
        Hybrid search combining semantic and full-text search.

        Args:
            query: Search query
            limit: Maximum results
            vector_weight: Weight for vector search

        Returns:
            List of search results
        """
        query_embedding = self.embed_query(query)

        results = self.vector_store.search_hybrid(
            query_embedding,
            query,
            limit=limit,
            vector_weight=vector_weight
        )

        return results

    def find_similar(
        self,
        paper_id: str,
        limit: int = 10
    ) -> list[dict]:
        """
        Find papers similar to a given paper.

        Args:
            paper_id: Source paper ID
            limit: Number of results

        Returns:
            List of similar papers
        """
        return self.vector_store.find_similar_to_paper(paper_id, limit)

    def get_embedding_dimension(self) -> int:
        """Get the embedding dimension of the current model."""
        model = self._get_model()
        return model.get_sentence_embedding_dimension()
