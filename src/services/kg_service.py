"""Knowledge Graph service: graph building, deduplication, and traversal."""

import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import structlog
from typing import Optional

from src.models.kg_models import (
    KGNode, KGEdge, KGCluster, NodeType, RelationType, PaperKnowledge
)
from src.storage.database import Database
from src.storage.vector_store import VectorStore
from src.extractors.knowledge_extractor import KnowledgeExtractor
from src.services.llm_provider import get_llm_provider

logger = structlog.get_logger(__name__)

DEDUP_THRESHOLD = 0.85  # Cosine similarity threshold for deduplication

# Node types worth deduplicating across papers (reusable concepts)
_DEDUP_NODE_TYPES = {NodeType.METHOD.value, NodeType.DATASET.value, NodeType.CONCEPT.value}


class KGService:
    """Builds and queries the knowledge graph."""

    def __init__(self, db: Database, vector_store: Optional[VectorStore] = None,
                 embedder=None, extractor: Optional[KnowledgeExtractor] = None):
        self.db = db
        self._vector_store = vector_store
        self._embedder = embedder
        self._extractor = extractor

    @property
    def vector_store(self):
        if self._vector_store is None:
            self._vector_store = VectorStore()
        return self._vector_store

    @property
    def embedder(self):
        if self._embedder is None:
            from src.embedders.embedder import Embedder
            self._embedder = Embedder()
        return self._embedder

    @property
    def extractor(self):
        if self._extractor is None:
            self._extractor = KnowledgeExtractor()
        return self._extractor

    def build_from_paper(self, paper_id: str) -> dict:
        """
        Build knowledge graph from a paper.
        Extract → batch embed → create/merge nodes → create edges → flush to LanceDB.
        """
        t_build_start = time.perf_counter()
        logger.info("kg_build_started", paper_id=paper_id)

        try:
            # Get paper and its markdown
            paper = self.db.get_paper(paper_id)
            if not paper:
                raise ValueError(f"Paper not found: {paper_id}")

            # Read markdown
            markdown = ""
            if paper.markdown_path:
                md_path = Path(paper.markdown_path)
                if md_path.exists():
                    with open(md_path, "r", encoding="utf-8") as f:
                        markdown = f.read()

            if not markdown and not paper.abstract:
                logger.warning("kg_no_content", paper_id=paper_id)
                self.db.update_kg_status(paper_id, "failed")
                return {"status": "failed", "reason": "no content"}

            # Extract knowledge
            t0 = time.perf_counter()
            knowledge = self.extractor.extract(paper_id, markdown, paper.abstract or "")
            t_extraction = time.perf_counter() - t0

            # --- Batch embed all texts upfront ---
            t0 = time.perf_counter()
            embed_items = []  # list of (key, text) to embed

            for method in knowledge.methods:
                embed_items.append((f"node:{method.name.lower()}:{NodeType.METHOD.value}",
                                    f"{method.name}: {method.description[:200]}"))
            for claim in knowledge.claims:
                name = claim.text[:100]
                embed_items.append((f"node:{name.lower()}:{NodeType.CONCEPT.value}",
                                    f"{name}: {claim.text[:200]}"))
            for result in knowledge.results:
                name = f"{result.method} - {result.metric}: {result.value}"
                desc = (f"{result.method} achieves {result.value} on {result.metric}" +
                        (f" ({result.dataset})" if result.dataset else ""))
                embed_items.append((f"node:{name.lower()}:{NodeType.RESULT.value}",
                                    f"{name}: {desc[:200]}"))
                if result.dataset:
                    embed_items.append((f"node:{result.dataset.lower()}:{NodeType.DATASET.value}",
                                        f"{result.dataset}: Benchmark dataset: {result.dataset}"[:200]))
            for limitation in knowledge.limitations:
                name = limitation[:100]
                embed_items.append((f"node:{name.lower()}:{NodeType.LIMITATION.value}",
                                    f"{name}: {limitation[:200]}"))
            for direction in knowledge.future_directions:
                name = direction[:100]
                embed_items.append((f"node:{name.lower()}:{NodeType.FUTURE_DIRECTION.value}",
                                    f"{name}: {direction[:200]}"))
            # Relation source/target names for resolve
            for relation in knowledge.relations:
                if relation.source.strip():
                    embed_items.append((f"resolve:{relation.source.lower()}", relation.source))
                if relation.target.strip():
                    embed_items.append((f"resolve:{relation.target.lower()}", relation.target))

            # Deduplicate texts to embed
            seen_keys = {}
            unique_texts = []
            for key, text in embed_items:
                if key not in seen_keys:
                    seen_keys[key] = len(unique_texts)
                    unique_texts.append(text)

            # Single batch embedding call
            if unique_texts:
                all_embeddings = self.embedder.embed_texts(unique_texts, is_query=True)
            else:
                all_embeddings = np.array([])

            # Build embedding lookup: key -> embedding
            embedding_cache: dict[str, np.ndarray] = {}
            for key, idx in seen_keys.items():
                embedding_cache[key] = all_embeddings[idx]

            t_batch_embed = time.perf_counter() - t0
            logger.info("timing_batch_embed", paper_id=paper_id,
                        texts=len(unique_texts),
                        duration_ms=round(t_batch_embed * 1000, 1))

            # Session cache: (name_lower, node_type) -> (node_id, embedding)
            session_cache: dict[tuple[str, str], tuple[str, np.ndarray]] = {}
            # Pending LanceDB inserts (batched)
            pending_vectors: list[dict] = []

            # Create/merge nodes
            t0 = time.perf_counter()
            node_map = {}  # name -> node_id mapping for edge creation
            stats = {"nodes_created": 0, "nodes_merged": 0, "edges_created": 0}

            # Process methods
            for method in knowledge.methods:
                emb_key = f"node:{method.name.lower()}:{NodeType.METHOD.value}"
                node_id = self._create_or_merge_node(
                    name=method.name,
                    node_type=NodeType.METHOD.value,
                    description=method.description,
                    aliases=method.aliases,
                    paper_id=paper_id,
                    properties={"builds_on": method.builds_on},
                    embedding=embedding_cache.get(emb_key),
                    session_cache=session_cache,
                    pending_vectors=pending_vectors,
                )
                node_map[method.name.lower()] = node_id
                if node_id.startswith("node_"):
                    stats["nodes_created"] += 1
                else:
                    stats["nodes_merged"] += 1

            # Process claims as concept nodes
            for claim in knowledge.claims:
                name = claim.text[:100]
                emb_key = f"node:{name.lower()}:{NodeType.CONCEPT.value}"
                node_id = self._create_or_merge_node(
                    name=name,
                    node_type=NodeType.CONCEPT.value,
                    description=claim.text,
                    aliases=[],
                    paper_id=paper_id,
                    properties={"confidence": claim.confidence, "evidence_type": claim.evidence_type},
                    embedding=embedding_cache.get(emb_key),
                    session_cache=session_cache,
                    pending_vectors=pending_vectors,
                )
                stats["nodes_created"] += 1

            # Process results
            for result in knowledge.results:
                name = f"{result.method} - {result.metric}: {result.value}"
                emb_key = f"node:{name.lower()}:{NodeType.RESULT.value}"
                node_id = self._create_or_merge_node(
                    name=name,
                    node_type=NodeType.RESULT.value,
                    description=f"{result.method} achieves {result.value} on {result.metric}" +
                               (f" ({result.dataset})" if result.dataset else ""),
                    aliases=[],
                    paper_id=paper_id,
                    properties={
                        "method": result.method, "metric": result.metric,
                        "value": result.value, "dataset": result.dataset,
                        "baselines": result.baselines
                    },
                    embedding=embedding_cache.get(emb_key),
                    session_cache=session_cache,
                    pending_vectors=pending_vectors,
                )
                node_map[f"result_{result.method}_{result.metric}".lower()] = node_id
                stats["nodes_created"] += 1

                # Create dataset node if specified
                if result.dataset:
                    ds_emb_key = f"node:{result.dataset.lower()}:{NodeType.DATASET.value}"
                    ds_node_id = self._create_or_merge_node(
                        name=result.dataset,
                        node_type=NodeType.DATASET.value,
                        description=f"Benchmark dataset: {result.dataset}",
                        aliases=[],
                        paper_id=paper_id,
                        embedding=embedding_cache.get(ds_emb_key),
                        session_cache=session_cache,
                        pending_vectors=pending_vectors,
                    )
                    self._create_edge(
                        source_node_id=node_id,
                        target_node_id=ds_node_id,
                        relation_type=RelationType.EVALUATED_ON.value,
                        description=f"Evaluated on {result.dataset}",
                        paper_id=paper_id,
                        confidence=0.9
                    )
                    stats["edges_created"] += 1

            # Process limitations
            for limitation in knowledge.limitations:
                name = limitation[:100]
                emb_key = f"node:{name.lower()}:{NodeType.LIMITATION.value}"
                self._create_or_merge_node(
                    name=name,
                    node_type=NodeType.LIMITATION.value,
                    description=limitation,
                    aliases=[],
                    paper_id=paper_id,
                    embedding=embedding_cache.get(emb_key),
                    session_cache=session_cache,
                    pending_vectors=pending_vectors,
                )
                stats["nodes_created"] += 1

            # Process future directions
            for direction in knowledge.future_directions:
                name = direction[:100]
                emb_key = f"node:{name.lower()}:{NodeType.FUTURE_DIRECTION.value}"
                self._create_or_merge_node(
                    name=name,
                    node_type=NodeType.FUTURE_DIRECTION.value,
                    description=direction,
                    aliases=[],
                    paper_id=paper_id,
                    embedding=embedding_cache.get(emb_key),
                    session_cache=session_cache,
                    pending_vectors=pending_vectors,
                )
                stats["nodes_created"] += 1

            t_nodes = time.perf_counter() - t0
            total_nodes = stats["nodes_created"] + stats["nodes_merged"]
            logger.info("timing_nodes", paper_id=paper_id,
                        duration_ms=round(t_nodes * 1000, 1),
                        nodes_total=total_nodes,
                        per_node_ms=round(t_nodes / max(total_nodes, 1) * 1000, 1))

            # Process relations (edges)
            t0 = time.perf_counter()
            for relation in knowledge.relations:
                # Skip empty relation names
                if not relation.source.strip() or not relation.target.strip():
                    logger.warning("kg_skip_empty_relation",
                                   paper_id=paper_id,
                                   source=relation.source,
                                   target=relation.target,
                                   relation_type=relation.relation_type)
                    continue

                source_emb = embedding_cache.get(f"resolve:{relation.source.lower()}")
                target_emb = embedding_cache.get(f"resolve:{relation.target.lower()}")

                source_id = self._resolve_node_by_name(
                    relation.source, session_cache=session_cache, embedding=source_emb)
                target_id = self._resolve_node_by_name(
                    relation.target, session_cache=session_cache, embedding=target_emb)

                if source_id and target_id:
                    self._create_edge(
                        source_node_id=source_id,
                        target_node_id=target_id,
                        relation_type=relation.relation_type,
                        description=relation.description,
                        paper_id=paper_id,
                        confidence=relation.confidence
                    )
                    stats["edges_created"] += 1
                else:
                    # Create nodes for unresolved references
                    if not source_id:
                        source_id = self._create_or_merge_node(
                            name=relation.source, node_type=NodeType.CONCEPT.value,
                            description=f"Referenced concept: {relation.source}",
                            aliases=[], paper_id=paper_id,
                            embedding=source_emb,
                            session_cache=session_cache,
                            pending_vectors=pending_vectors,
                        )
                        stats["nodes_created"] += 1
                    if not target_id:
                        target_id = self._create_or_merge_node(
                            name=relation.target, node_type=NodeType.CONCEPT.value,
                            description=f"Referenced concept: {relation.target}",
                            aliases=[], paper_id=paper_id,
                            embedding=target_emb,
                            session_cache=session_cache,
                            pending_vectors=pending_vectors,
                        )
                        stats["nodes_created"] += 1

                    self._create_edge(
                        source_node_id=source_id,
                        target_node_id=target_id,
                        relation_type=relation.relation_type,
                        description=relation.description,
                        paper_id=paper_id,
                        confidence=relation.confidence
                    )
                    stats["edges_created"] += 1

            t_edges = time.perf_counter() - t0
            logger.info("timing_edges", paper_id=paper_id,
                        duration_ms=round(t_edges * 1000, 1),
                        edges_total=stats["edges_created"],
                        per_edge_ms=round(t_edges / max(stats["edges_created"], 1) * 1000, 1))

            # Flush pending vector inserts in a single batch
            t0 = time.perf_counter()
            if pending_vectors:
                self.vector_store.add_kg_nodes_batch(pending_vectors)
            t_flush = time.perf_counter() - t0
            logger.info("timing_vector_flush", paper_id=paper_id,
                        records=len(pending_vectors),
                        duration_ms=round(t_flush * 1000, 1))

            # Update paper status
            self.db.update_kg_status(paper_id, "completed")

            t_total = time.perf_counter() - t_build_start
            logger.info("timing_kg_build_total", paper_id=paper_id,
                        total_ms=round(t_total * 1000, 1),
                        extraction_ms=round(t_extraction * 1000, 1),
                        batch_embed_ms=round(t_batch_embed * 1000, 1),
                        nodes_ms=round(t_nodes * 1000, 1),
                        edges_ms=round(t_edges * 1000, 1),
                        flush_ms=round(t_flush * 1000, 1),
                        extraction_pct=round(t_extraction / t_total * 100, 1),
                        nodes_pct=round(t_nodes / t_total * 100, 1),
                        edges_pct=round(t_edges / t_total * 100, 1))
            logger.info("kg_build_completed", paper_id=paper_id, **stats)
            return {"status": "completed", **stats}

        except Exception as e:
            logger.error("kg_build_failed", paper_id=paper_id, error=str(e))
            self.db.update_kg_status(paper_id, "failed")
            return {"status": "failed", "error": str(e)}

    # ------------------------------------------------------------------
    # Multi-paper batch processing
    # ------------------------------------------------------------------

    def build_from_papers_batch(
        self,
        paper_ids: list[str],
        llm_workers: int = 3,
    ) -> list[dict]:
        """Process multiple papers with parallel LLM extraction, batched
        embeddings, shared session cache, and a single vector flush.

        Args:
            paper_ids: Papers to process.
            llm_workers: Number of threads for concurrent LLM extraction.

        Returns:
            List of per-paper result dicts (same format as build_from_paper).
        """
        t_total_start = time.perf_counter()
        logger.info("kg_batch_started", papers=len(paper_ids))

        # --- Phase 0: load markdown for each paper -----------------------
        paper_contents: dict[str, tuple] = {}  # paper_id -> (markdown, abstract)
        skipped: dict[str, dict] = {}
        for pid in paper_ids:
            paper = self.db.get_paper(pid)
            if not paper:
                skipped[pid] = {"status": "failed", "error": f"Paper not found: {pid}"}
                self.db.update_kg_status(pid, "failed")
                continue
            markdown = ""
            if paper.markdown_path:
                md_path = Path(paper.markdown_path)
                if md_path.exists():
                    markdown = md_path.read_text(encoding="utf-8")
            if not markdown and not paper.abstract:
                skipped[pid] = {"status": "failed", "reason": "no content"}
                self.db.update_kg_status(pid, "failed")
                continue
            paper_contents[pid] = (markdown, paper.abstract or "")

        # --- Phase 1: parallel LLM extraction ----------------------------
        t0 = time.perf_counter()
        extractions: dict[str, PaperKnowledge] = {}

        def _extract(pid: str) -> tuple[str, PaperKnowledge]:
            # Each thread gets its own extractor+LLM client to avoid shared state
            thread_extractor = KnowledgeExtractor()
            md, abstract = paper_contents[pid]
            return pid, thread_extractor.extract(pid, md, abstract)

        with ThreadPoolExecutor(max_workers=llm_workers) as pool:
            futures = {pool.submit(_extract, pid): pid for pid in paper_contents}
            for future in as_completed(futures):
                pid = futures[future]
                try:
                    _, knowledge = future.result()
                    extractions[pid] = knowledge
                except Exception as exc:
                    logger.error("kg_batch_extract_failed", paper_id=pid, error=str(exc))
                    skipped[pid] = {"status": "failed", "error": str(exc)}
                    self.db.update_kg_status(pid, "failed")

        t_extraction = time.perf_counter() - t0
        logger.info("timing_batch_extraction", papers=len(extractions),
                    duration_ms=round(t_extraction * 1000, 1))

        # --- Phase 2: collect & batch-embed all texts --------------------
        t0 = time.perf_counter()
        all_embed_items: list[tuple[str, str]] = []  # (key, text)
        for pid, knowledge in extractions.items():
            all_embed_items.extend(self._collect_embed_items(knowledge))

        seen_keys: dict[str, int] = {}
        unique_texts: list[str] = []
        for key, text in all_embed_items:
            if key not in seen_keys:
                seen_keys[key] = len(unique_texts)
                unique_texts.append(text)

        if unique_texts:
            all_embeddings = self.embedder.embed_texts(unique_texts, is_query=True)
        else:
            all_embeddings = np.array([])

        embedding_cache: dict[str, np.ndarray] = {
            key: all_embeddings[idx] for key, idx in seen_keys.items()
        }

        t_batch_embed = time.perf_counter() - t0
        logger.info("timing_batch_embed_all", texts=len(unique_texts),
                    duration_ms=round(t_batch_embed * 1000, 1))

        # --- Phase 3: node/edge creation (shared cache + pending list) ---
        session_cache: dict[tuple[str, str], tuple[str, np.ndarray]] = {}
        pending_vectors: list[dict] = []
        results: list[dict] = []

        t0 = time.perf_counter()
        for pid, knowledge in extractions.items():
            try:
                stats = self._process_knowledge(
                    paper_id=pid,
                    knowledge=knowledge,
                    embedding_cache=embedding_cache,
                    session_cache=session_cache,
                    pending_vectors=pending_vectors,
                )
                self.db.update_kg_status(pid, "completed")
                results.append({"paper_id": pid, "status": "completed", **stats})
            except Exception as exc:
                logger.error("kg_batch_process_failed", paper_id=pid, error=str(exc))
                self.db.update_kg_status(pid, "failed")
                results.append({"paper_id": pid, "status": "failed", "error": str(exc)})

        t_process = time.perf_counter() - t0

        # --- Phase 4: single vector flush --------------------------------
        t0 = time.perf_counter()
        if pending_vectors:
            self.vector_store.add_kg_nodes_batch(pending_vectors)
        t_flush = time.perf_counter() - t0

        t_total = time.perf_counter() - t_total_start
        logger.info("timing_kg_batch_total",
                    papers=len(extractions),
                    total_ms=round(t_total * 1000, 1),
                    extraction_ms=round(t_extraction * 1000, 1),
                    embed_ms=round(t_batch_embed * 1000, 1),
                    process_ms=round(t_process * 1000, 1),
                    flush_ms=round(t_flush * 1000, 1),
                    vectors_flushed=len(pending_vectors))

        # Append skipped papers
        for pid, res in skipped.items():
            results.append({"paper_id": pid, **res})

        return results

    # ------------------------------------------------------------------
    # Internal helpers shared by single and batch paths
    # ------------------------------------------------------------------

    @staticmethod
    def _collect_embed_items(knowledge: PaperKnowledge) -> list[tuple[str, str]]:
        """Collect (cache_key, text) pairs for all items that need embedding."""
        items: list[tuple[str, str]] = []

        for method in knowledge.methods:
            items.append((f"node:{method.name.lower()}:{NodeType.METHOD.value}",
                          f"{method.name}: {method.description[:200]}"))
        for claim in knowledge.claims:
            name = claim.text[:100]
            items.append((f"node:{name.lower()}:{NodeType.CONCEPT.value}",
                          f"{name}: {claim.text[:200]}"))
        for result in knowledge.results:
            name = f"{result.method} - {result.metric}: {result.value}"
            desc = (f"{result.method} achieves {result.value} on {result.metric}" +
                    (f" ({result.dataset})" if result.dataset else ""))
            items.append((f"node:{name.lower()}:{NodeType.RESULT.value}",
                          f"{name}: {desc[:200]}"))
            if result.dataset:
                items.append((f"node:{result.dataset.lower()}:{NodeType.DATASET.value}",
                              f"{result.dataset}: Benchmark dataset: {result.dataset}"[:200]))
        for limitation in knowledge.limitations:
            name = limitation[:100]
            items.append((f"node:{name.lower()}:{NodeType.LIMITATION.value}",
                          f"{name}: {limitation[:200]}"))
        for direction in knowledge.future_directions:
            name = direction[:100]
            items.append((f"node:{name.lower()}:{NodeType.FUTURE_DIRECTION.value}",
                          f"{name}: {direction[:200]}"))
        for relation in knowledge.relations:
            if relation.source.strip():
                items.append((f"resolve:{relation.source.lower()}", relation.source))
            if relation.target.strip():
                items.append((f"resolve:{relation.target.lower()}", relation.target))
        return items

    def _process_knowledge(
        self,
        paper_id: str,
        knowledge: PaperKnowledge,
        embedding_cache: dict[str, np.ndarray],
        session_cache: dict,
        pending_vectors: list,
    ) -> dict:
        """Create/merge nodes and edges for a single paper's knowledge.

        Returns stats dict with nodes_created, nodes_merged, edges_created.
        """
        node_map: dict[str, str] = {}
        stats = {"nodes_created": 0, "nodes_merged": 0, "edges_created": 0}

        # --- Nodes -------------------------------------------------------
        for method in knowledge.methods:
            emb_key = f"node:{method.name.lower()}:{NodeType.METHOD.value}"
            node_id = self._create_or_merge_node(
                name=method.name, node_type=NodeType.METHOD.value,
                description=method.description, aliases=method.aliases,
                paper_id=paper_id, properties={"builds_on": method.builds_on},
                embedding=embedding_cache.get(emb_key),
                session_cache=session_cache, pending_vectors=pending_vectors,
            )
            node_map[method.name.lower()] = node_id
            if node_id.startswith("node_"):
                stats["nodes_created"] += 1
            else:
                stats["nodes_merged"] += 1

        for claim in knowledge.claims:
            name = claim.text[:100]
            emb_key = f"node:{name.lower()}:{NodeType.CONCEPT.value}"
            self._create_or_merge_node(
                name=name, node_type=NodeType.CONCEPT.value,
                description=claim.text, aliases=[], paper_id=paper_id,
                properties={"confidence": claim.confidence, "evidence_type": claim.evidence_type},
                embedding=embedding_cache.get(emb_key),
                session_cache=session_cache, pending_vectors=pending_vectors,
            )
            stats["nodes_created"] += 1

        for result in knowledge.results:
            name = f"{result.method} - {result.metric}: {result.value}"
            emb_key = f"node:{name.lower()}:{NodeType.RESULT.value}"
            node_id = self._create_or_merge_node(
                name=name, node_type=NodeType.RESULT.value,
                description=(f"{result.method} achieves {result.value} on {result.metric}" +
                             (f" ({result.dataset})" if result.dataset else "")),
                aliases=[], paper_id=paper_id,
                properties={"method": result.method, "metric": result.metric,
                            "value": result.value, "dataset": result.dataset,
                            "baselines": result.baselines},
                embedding=embedding_cache.get(emb_key),
                session_cache=session_cache, pending_vectors=pending_vectors,
            )
            node_map[f"result_{result.method}_{result.metric}".lower()] = node_id
            stats["nodes_created"] += 1

            if result.dataset:
                ds_emb_key = f"node:{result.dataset.lower()}:{NodeType.DATASET.value}"
                ds_node_id = self._create_or_merge_node(
                    name=result.dataset, node_type=NodeType.DATASET.value,
                    description=f"Benchmark dataset: {result.dataset}",
                    aliases=[], paper_id=paper_id,
                    embedding=embedding_cache.get(ds_emb_key),
                    session_cache=session_cache, pending_vectors=pending_vectors,
                )
                self._create_edge(
                    source_node_id=node_id, target_node_id=ds_node_id,
                    relation_type=RelationType.EVALUATED_ON.value,
                    description=f"Evaluated on {result.dataset}",
                    paper_id=paper_id, confidence=0.9,
                )
                stats["edges_created"] += 1

        for limitation in knowledge.limitations:
            name = limitation[:100]
            emb_key = f"node:{name.lower()}:{NodeType.LIMITATION.value}"
            self._create_or_merge_node(
                name=name, node_type=NodeType.LIMITATION.value,
                description=limitation, aliases=[], paper_id=paper_id,
                embedding=embedding_cache.get(emb_key),
                session_cache=session_cache, pending_vectors=pending_vectors,
            )
            stats["nodes_created"] += 1

        for direction in knowledge.future_directions:
            name = direction[:100]
            emb_key = f"node:{name.lower()}:{NodeType.FUTURE_DIRECTION.value}"
            self._create_or_merge_node(
                name=name, node_type=NodeType.FUTURE_DIRECTION.value,
                description=direction, aliases=[], paper_id=paper_id,
                embedding=embedding_cache.get(emb_key),
                session_cache=session_cache, pending_vectors=pending_vectors,
            )
            stats["nodes_created"] += 1

        # --- Edges -------------------------------------------------------
        for relation in knowledge.relations:
            if not relation.source.strip() or not relation.target.strip():
                continue

            source_emb = embedding_cache.get(f"resolve:{relation.source.lower()}")
            target_emb = embedding_cache.get(f"resolve:{relation.target.lower()}")

            source_id = self._resolve_node_by_name(
                relation.source, session_cache=session_cache, embedding=source_emb)
            target_id = self._resolve_node_by_name(
                relation.target, session_cache=session_cache, embedding=target_emb)

            if not source_id:
                source_id = self._create_or_merge_node(
                    name=relation.source, node_type=NodeType.CONCEPT.value,
                    description=f"Referenced concept: {relation.source}",
                    aliases=[], paper_id=paper_id, embedding=source_emb,
                    session_cache=session_cache, pending_vectors=pending_vectors,
                )
                stats["nodes_created"] += 1
            if not target_id:
                target_id = self._create_or_merge_node(
                    name=relation.target, node_type=NodeType.CONCEPT.value,
                    description=f"Referenced concept: {relation.target}",
                    aliases=[], paper_id=paper_id, embedding=target_emb,
                    session_cache=session_cache, pending_vectors=pending_vectors,
                )
                stats["nodes_created"] += 1

            self._create_edge(
                source_node_id=source_id, target_node_id=target_id,
                relation_type=relation.relation_type,
                description=relation.description,
                paper_id=paper_id, confidence=relation.confidence,
            )
            stats["edges_created"] += 1

        logger.info("kg_build_completed", paper_id=paper_id, **stats)
        return stats

    def _create_or_merge_node(self, name: str, node_type: str, description: str,
                               aliases: list, paper_id: str,
                               properties: dict = None,
                               embedding: np.ndarray | None = None,
                               session_cache: dict | None = None,
                               pending_vectors: list | None = None) -> str:
        """Create a new node or merge into existing one via dedup."""
        import json as _json

        cache_key = (name.lower(), node_type)

        # Check session cache first (avoids LanceDB search for nodes created this session)
        if session_cache is not None and cache_key in session_cache:
            existing_id, _ = session_cache[cache_key]
            logger.debug("kg_node_cache_hit", node_id=existing_id, name=name[:50])
            return existing_id

        # Use pre-computed embedding or compute on the fly
        if embedding is None:
            embed_text = f"{name}: {description[:200]}"
            embedding = self.embedder.embed_query(embed_text)

        # Only search LanceDB for dedup on reusable node types (METHOD, DATASET, CONCEPT)
        # RESULT, LIMITATION, FUTURE_DIRECTION are paper-specific — skip expensive search
        if node_type in _DEDUP_NODE_TYPES:
            t0 = time.perf_counter()
            candidates = self.vector_store.search_kg_nodes(
                query_embedding=embedding, limit=5, node_types=[node_type]
            )
            t_search = time.perf_counter() - t0
            logger.debug("timing_node_dedup", name=name[:50],
                         search_ms=round(t_search * 1000, 1),
                         candidates=len(candidates))

            for candidate in candidates:
                similarity = 1.0 - candidate["score"]  # LanceDB returns distance
                if similarity > DEDUP_THRESHOLD:
                    existing = self.db.get_kg_node(candidate["id"])
                    if existing:
                        existing_aliases = set(a.lower() for a in existing.aliases)
                        new_aliases = set(a.lower() for a in aliases)

                        if similarity > DEDUP_THRESHOLD or existing_aliases & new_aliases:
                            merged_papers = list(set(existing.source_paper_ids + [paper_id]))
                            merged_aliases = list(set(existing.aliases + aliases))
                            merged_props = {**(existing.properties or {}), **(properties or {})}

                            self.db.update_kg_node(
                                existing.id,
                                source_paper_ids=merged_papers,
                                aliases=merged_aliases,
                                properties=merged_props
                            )

                            if session_cache is not None:
                                session_cache[cache_key] = (existing.id, embedding)

                            logger.debug("kg_node_merged", node_id=existing.id, name=name)
                            return existing.id

        # No duplicate found — create new node
        node_id = f"node_{uuid.uuid4().hex[:12]}"
        node = KGNode(
            id=node_id,
            node_type=node_type,
            name=name,
            description=description,
            aliases=aliases,
            source_paper_ids=[paper_id],
            properties=properties or {}
        )

        self.db.insert_kg_node(node)

        # Queue vector insert for batch flush instead of individual add
        record = {
            "id": node_id,
            "node_type": node_type,
            "name": name,
            "description": description[:500],
            "source_paper_ids": _json.dumps([paper_id]),
            "cluster_id": "",
            "vector": embedding.tolist(),
        }
        if pending_vectors is not None:
            pending_vectors.append(record)
        else:
            # Fallback: immediate insert (shouldn't happen in normal flow)
            self.vector_store.add_kg_node(
                node_id=node_id, node_type=node_type, name=name,
                description=description, source_paper_ids=[paper_id],
                cluster_id="", embedding=embedding
            )

        # Update session cache
        if session_cache is not None:
            session_cache[cache_key] = (node_id, embedding)

        logger.debug("timing_node_create", node_id=node_id, name=name[:50])
        return node_id

    def _create_edge(self, source_node_id: str, target_node_id: str,
                     relation_type: str, description: str, paper_id: str,
                     confidence: float = 0.5, evidence_chunk_ids: list = None) -> str:
        """Create an edge between two nodes."""
        edge_id = f"edge_{uuid.uuid4().hex[:12]}"

        # Validate relation type
        try:
            RelationType(relation_type)
        except ValueError:
            relation_type = "USES"  # Default fallback

        edge = KGEdge(
            id=edge_id,
            source_node_id=source_node_id,
            target_node_id=target_node_id,
            relation_type=relation_type,
            description=description,
            source_paper_id=paper_id,
            confidence=confidence,
            evidence_chunk_ids=evidence_chunk_ids or []
        )
        self.db.insert_kg_edge(edge)
        return edge_id

    def _resolve_node_by_name(self, name: str,
                              session_cache: dict | None = None,
                              embedding: np.ndarray | None = None) -> Optional[str]:
        """Try to find an existing node by name using cache, FTS, or embedding search."""
        # Check session cache first (matches any node type with this name)
        if session_cache is not None:
            for (cached_name, _node_type), (node_id, _emb) in session_cache.items():
                if cached_name == name.lower():
                    logger.debug("timing_resolve_node", name=name[:50], resolved_by="cache")
                    return node_id

        # Try FTS
        t0 = time.perf_counter()
        nodes = self.db.search_kg_nodes_fts(name, limit=1)
        t_fts = time.perf_counter() - t0
        if nodes and nodes[0].name.lower() == name.lower():
            logger.debug("timing_resolve_node", name=name[:50],
                         fts_ms=round(t_fts * 1000, 1), resolved_by="fts")
            return nodes[0].id

        # Try embedding search with pre-computed or on-the-fly embedding
        if embedding is None:
            embedding = self.embedder.embed_query(name)

        t0 = time.perf_counter()
        candidates = self.vector_store.search_kg_nodes(embedding, limit=1)
        t_search = time.perf_counter() - t0
        logger.debug("timing_resolve_node", name=name[:50],
                     fts_ms=round(t_fts * 1000, 1),
                     search_ms=round(t_search * 1000, 1),
                     resolved_by="vector" if candidates and (1.0 - candidates[0]["score"]) > 0.9 else "none")
        if candidates and (1.0 - candidates[0]["score"]) > 0.9:
            return candidates[0]["id"]

        return None

    # ======================================
    # Query Methods
    # ======================================

    def traverse(self, start_node_id: str, relation_types: Optional[list[str]] = None,
                 max_depth: int = 3, min_confidence: float = 0.5) -> dict:
        """Traverse graph from a node."""
        return self.db.traverse_graph(start_node_id, relation_types, max_depth, min_confidence)

    def search_nodes(self, query: str, node_types: Optional[list[str]] = None,
                     limit: int = 10) -> list[dict]:
        """Search nodes by semantic similarity."""
        embedding = self.embedder.embed_query(query)
        return self.vector_store.search_kg_nodes(embedding, limit, node_types)

    def get_node_with_relations(self, node_id: str, min_confidence: float = 0.5) -> Optional[dict]:
        """Get a node with all its edges and connected nodes."""
        node = self.db.get_kg_node(node_id)
        if not node:
            return None

        edges = self.db.get_edges_for_node(node_id, min_confidence)

        # Get neighbor nodes
        neighbor_ids = set()
        for edge in edges:
            if edge.source_node_id != node_id:
                neighbor_ids.add(edge.source_node_id)
            if edge.target_node_id != node_id:
                neighbor_ids.add(edge.target_node_id)

        neighbors = []
        for nid in neighbor_ids:
            n = self.db.get_kg_node(nid)
            if n:
                neighbors.append(n)

        return {"node": node, "edges": edges, "neighbors": neighbors}

    def get_stats(self) -> dict:
        """Get KG statistics."""
        return self.db.get_kg_stats()
