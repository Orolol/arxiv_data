"""Clustering service for knowledge graph nodes."""

import uuid
import numpy as np
import structlog
from typing import Optional

from sklearn.cluster import AgglomerativeClustering

from src.models.kg_models import KGCluster
from src.storage.database import Database
from src.storage.vector_store import VectorStore
from src.services.llm_provider import LLMProvider, get_llm_provider

logger = structlog.get_logger(__name__)

REFRESH_THRESHOLD = 0.20  # 20% change triggers summary refresh


class ClusterService:
    """Clusters KG nodes into research sub-domains with LLM summaries."""

    def __init__(self, db: Database, vector_store: Optional[VectorStore] = None,
                 llm_provider: Optional[LLMProvider] = None, embedder=None):
        self.db = db
        self._vector_store = vector_store
        self._llm = llm_provider
        self._embedder = embedder

    @property
    def vector_store(self):
        if self._vector_store is None:
            self._vector_store = VectorStore()
        return self._vector_store

    @property
    def llm(self):
        if self._llm is None:
            self._llm = get_llm_provider()
        return self._llm

    @property
    def embedder(self):
        if self._embedder is None:
            from src.embedders.embedder import Embedder
            self._embedder = Embedder()
        return self._embedder

    def cluster_nodes(self, distance_threshold: float = 0.5,
                      node_types: Optional[list[str]] = None) -> list[str]:
        """
        Cluster KG nodes using agglomerative clustering.
        Returns list of created cluster IDs.
        """
        logger.info("clustering_started", threshold=distance_threshold)

        # Get all node vectors
        all_vectors = self.vector_store.get_all_kg_node_vectors()

        if not all_vectors:
            logger.warning("clustering_no_nodes")
            return []

        # Filter by node types if specified
        if node_types:
            all_vectors = [v for v in all_vectors if v["node_type"] in node_types]

        if len(all_vectors) < 2:
            logger.warning("clustering_insufficient_nodes", count=len(all_vectors))
            return []

        # Build matrix
        ids = [v["id"] for v in all_vectors]
        names = {v["id"]: v["name"] for v in all_vectors}
        vectors = np.array([v["vector"] for v in all_vectors])

        # Normalize for cosine distance
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        norms[norms == 0] = 1
        vectors_normalized = vectors / norms

        # Agglomerative clustering with cosine distance
        clustering = AgglomerativeClustering(
            n_clusters=None,
            distance_threshold=distance_threshold,
            metric="cosine",
            linkage="average"
        )
        labels = clustering.fit_predict(vectors_normalized)

        # Group nodes by cluster
        cluster_groups = {}
        for node_id, label in zip(ids, labels):
            if label not in cluster_groups:
                cluster_groups[label] = []
            cluster_groups[label].append(node_id)

        # Create cluster records
        created_cluster_ids = []
        for label, node_ids in cluster_groups.items():
            cluster_id = f"cluster_{uuid.uuid4().hex[:12]}"

            # Get representative name from largest node
            cluster_names = [names.get(nid, "") for nid in node_ids]
            cluster_name = max(cluster_names, key=len) if cluster_names else f"Cluster {label}"

            # Collect unique papers
            paper_ids = set()
            for nid in node_ids:
                node = self.db.get_kg_node(nid)
                if node:
                    paper_ids.update(node.source_paper_ids)

            cluster = KGCluster(
                id=cluster_id,
                name=cluster_name[:200],
                description=f"Cluster of {len(node_ids)} related nodes",
                node_count=len(node_ids),
                paper_count=len(paper_ids)
            )
            self.db.insert_kg_cluster(cluster)

            # Update nodes with cluster assignment
            for nid in node_ids:
                self.db.update_kg_node(nid, cluster_id=cluster_id)

            # Embed cluster
            embed_text = f"{cluster_name}: cluster of {len(node_ids)} nodes"
            embedding = self.embedder.embed_query(embed_text)
            self.vector_store.add_kg_cluster(
                cluster_id=cluster_id, name=cluster_name,
                summary="", parent_cluster_id="",
                embedding=embedding
            )

            created_cluster_ids.append(cluster_id)

        logger.info("clustering_completed", clusters=len(created_cluster_ids),
                    total_nodes=len(ids))

        # Generate summaries for all clusters
        for cluster_id in created_cluster_ids:
            try:
                self.generate_cluster_summary(cluster_id)
            except Exception as e:
                logger.warning("cluster_summary_failed", cluster_id=cluster_id, error=str(e))

        return created_cluster_ids

    def generate_cluster_summary(self, cluster_id: str) -> Optional[KGCluster]:
        """Generate LLM summary for a cluster including key_findings and open_questions."""
        cluster = self.db.get_kg_cluster(cluster_id)
        if not cluster:
            return None

        # Get nodes in this cluster
        nodes = self.db.get_kg_nodes_by_cluster(cluster_id)
        if not nodes:
            return None

        # Build context for LLM
        node_descriptions = []
        for node in nodes[:30]:  # Limit to avoid context overflow
            node_descriptions.append(f"- [{node.node_type}] {node.name}: {node.description[:200]}")

        prompt = f"""Analyze this cluster of {len(nodes)} research concepts and provide:

Cluster nodes:
{chr(10).join(node_descriptions)}

Provide:
1. A concise NAME for this research sub-domain (5-10 words)
2. A SUMMARY paragraph (3-5 sentences) describing this research area
3. KEY FINDINGS: 3-5 most important findings in this cluster
4. OPEN QUESTIONS: 2-4 unanswered research questions based on gaps in the cluster

Format your response as:
NAME: [name]
SUMMARY: [summary]
KEY FINDINGS:
- [finding 1]
- [finding 2]
- [finding 3]
OPEN QUESTIONS:
- [question 1]
- [question 2]"""

        try:
            response = self.llm.generate(prompt, system_prompt="You are a research domain expert. Analyze the cluster of research concepts and provide a structured summary.")

            # Parse response
            name = cluster.name
            summary = ""
            key_findings = []
            open_questions = []

            current_section = None
            for line in response.split("\n"):
                line = line.strip()
                if line.startswith("NAME:"):
                    name = line[5:].strip()
                elif line.startswith("SUMMARY:"):
                    summary = line[8:].strip()
                    current_section = "summary"
                elif line.startswith("KEY FINDINGS:"):
                    current_section = "findings"
                elif line.startswith("OPEN QUESTIONS:"):
                    current_section = "questions"
                elif line.startswith("- ") or line.startswith("* "):
                    item = line[2:].strip()
                    if current_section == "findings":
                        key_findings.append(item)
                    elif current_section == "questions":
                        open_questions.append(item)
                elif current_section == "summary" and line:
                    summary += " " + line

            # Update cluster
            self.db.update_kg_cluster(
                cluster_id,
                name=name[:200],
                summary=summary,
                key_findings=key_findings,
                open_questions=open_questions,
                last_summary_node_count=cluster.node_count
            )

            logger.info("cluster_summary_generated", cluster_id=cluster_id,
                        findings=len(key_findings), questions=len(open_questions))

            return self.db.get_kg_cluster(cluster_id)

        except Exception as e:
            logger.error("cluster_summary_generation_failed", cluster_id=cluster_id, error=str(e))
            return None

    def assign_to_cluster(self, node_id: str) -> Optional[str]:
        """Assign a single node to the nearest existing cluster."""
        node = self.db.get_kg_node(node_id)
        if not node:
            return None

        # Embed the node
        embed_text = f"{node.name}: {node.description[:200]}"
        embedding = self.embedder.embed_query(embed_text)

        # Find nearest cluster
        clusters = self.vector_store.search_kg_clusters(embedding, limit=1)
        if clusters and (1.0 - clusters[0]["score"]) > 0.5:
            cluster_id = clusters[0]["id"]
            self.db.update_kg_node(node_id, cluster_id=cluster_id)

            # Update cluster counts
            cluster = self.db.get_kg_cluster(cluster_id)
            if cluster:
                new_count = cluster.node_count + 1
                self.db.update_kg_cluster(cluster_id, node_count=new_count)

                # Check if summary needs refresh
                if cluster.last_summary_node_count > 0:
                    change_pct = (new_count - cluster.last_summary_node_count) / cluster.last_summary_node_count
                    if change_pct >= REFRESH_THRESHOLD:
                        self.generate_cluster_summary(cluster_id)

            return cluster_id

        return None

    def refresh_stale_summaries(self) -> int:
        """Refresh summaries for clusters where node_count changed by >= 20%."""
        clusters = self.db.get_all_kg_clusters()
        refreshed = 0

        for cluster in clusters:
            if cluster.last_summary_node_count > 0:
                change_pct = abs(cluster.node_count - cluster.last_summary_node_count) / cluster.last_summary_node_count
                if change_pct >= REFRESH_THRESHOLD:
                    self.generate_cluster_summary(cluster.id)
                    refreshed += 1

        logger.info("stale_summaries_refreshed", count=refreshed)
        return refreshed
