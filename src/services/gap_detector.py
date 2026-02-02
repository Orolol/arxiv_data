"""Research gap detection from knowledge graph structure and content."""

import structlog
from typing import Optional
from datetime import datetime, timedelta

from src.storage.database import Database

logger = structlog.get_logger(__name__)


class GapDetector:
    """Detects research gaps from the knowledge graph."""

    def __init__(self, db: Database, embedder=None, vector_store=None):
        self.db = db
        self._embedder = embedder
        self._vector_store = vector_store

    @property
    def embedder(self):
        if self._embedder is None:
            from src.embedders.embedder import Embedder
            self._embedder = Embedder()
        return self._embedder

    @property
    def vector_store(self):
        if self._vector_store is None:
            from src.storage.vector_store import VectorStore
            self._vector_store = VectorStore()
        return self._vector_store

    def find_gaps(self, topic: Optional[str] = None,
                  gap_types: Optional[list[str]] = None) -> list[dict]:
        """
        Unified entry point for gap detection.

        Args:
            topic: Optional topic to focus on
            gap_types: List of gap types to detect. Options:
                - combination: Unexplored technique combinations
                - scaling: Results only at small scale
                - contradiction: Unresolved contradictions
                - stale_direction: Future directions never followed up
                If None, all types are detected.
        """
        all_types = gap_types or ["combination", "scaling", "contradiction", "stale_direction"]
        gaps = []

        if "combination" in all_types:
            gaps.extend(self.detect_combination_gaps(topic))
        if "scaling" in all_types:
            gaps.extend(self.detect_scaling_gaps(topic))
        if "contradiction" in all_types:
            gaps.extend(self.detect_contradiction_opportunities(topic))
        if "stale_direction" in all_types:
            gaps.extend(self.detect_stale_directions(months=12, topic=topic))

        logger.info("gap_detection_completed", total_gaps=len(gaps), types=all_types)
        return gaps

    def detect_combination_gaps(self, topic: Optional[str] = None) -> list[dict]:
        """
        Find methods that each improve the same concept but have never been combined.
        """
        gaps = []

        with self.db._get_connection() as conn:
            cursor = conn.cursor()

            # Find concepts improved by multiple methods
            query = """
                SELECT e1.target_node_id as concept_id,
                       e1.source_node_id as method_a_id,
                       e2.source_node_id as method_b_id
                FROM kg_edges e1
                JOIN kg_edges e2 ON e1.target_node_id = e2.target_node_id
                    AND e1.source_node_id < e2.source_node_id
                WHERE e1.relation_type = 'IMPROVES'
                  AND e2.relation_type = 'IMPROVES'
                  AND NOT EXISTS (
                    SELECT 1 FROM kg_edges e3
                    WHERE (e3.source_node_id = e1.source_node_id AND e3.target_node_id = e2.source_node_id)
                       OR (e3.source_node_id = e2.source_node_id AND e3.target_node_id = e1.source_node_id)
                  )
            """
            cursor.execute(query)

            for row in cursor.fetchall():
                concept = self.db.get_kg_node(row["concept_id"])
                method_a = self.db.get_kg_node(row["method_a_id"])
                method_b = self.db.get_kg_node(row["method_b_id"])

                if concept and method_a and method_b:
                    # Filter by topic if specified
                    if topic:
                        topic_lower = topic.lower()
                        relevant = any(topic_lower in (n.name + " " + n.description).lower()
                                      for n in [concept, method_a, method_b])
                        if not relevant:
                            continue

                    gaps.append({
                        "type": "combination",
                        "description": f"Methods '{method_a.name}' and '{method_b.name}' both improve "
                                      f"'{concept.name}' but have never been combined.",
                        "evidence": {
                            "concept": {"id": concept.id, "name": concept.name},
                            "method_a": {"id": method_a.id, "name": method_a.name},
                            "method_b": {"id": method_b.id, "name": method_b.name}
                        },
                        "related_nodes": [concept.id, method_a.id, method_b.id]
                    })

        return gaps[:20]  # Limit results

    def detect_scaling_gaps(self, topic: Optional[str] = None) -> list[dict]:
        """Find results that only exist at small scale."""
        gaps = []

        # Get result nodes with scale information
        result_nodes = self.db.get_kg_nodes_by_type("result")

        for node in result_nodes:
            props = node.properties or {}
            # Check for scale indicators in properties or description
            desc_lower = (node.description or "").lower()
            has_small_scale = any(indicator in desc_lower for indicator in [
                "small", "base", "tiny", "mini", "7b", "3b", "1b",
                "million param", "small-scale", "limited"
            ])
            has_large_scale = any(indicator in desc_lower for indicator in [
                "large", "70b", "175b", "billion", "xl", "xxl",
                "large-scale", "full-scale"
            ])

            if has_small_scale and not has_large_scale:
                if topic:
                    if topic.lower() not in (node.name + " " + node.description).lower():
                        continue

                gaps.append({
                    "type": "scaling",
                    "description": f"Result '{node.name}' only has evidence at small scale. "
                                  f"No large-scale validation found.",
                    "evidence": {
                        "result": {"id": node.id, "name": node.name},
                        "papers": node.source_paper_ids
                    },
                    "related_nodes": [node.id]
                })

        return gaps[:20]

    def detect_contradiction_opportunities(self, topic: Optional[str] = None) -> list[dict]:
        """Find contradictions without resolution."""
        gaps = []

        with self.db._get_connection() as conn:
            cursor = conn.cursor()

            # Find CONTRADICTS edges
            cursor.execute("""
                SELECT * FROM kg_edges WHERE relation_type = 'CONTRADICTS'
            """)

            for row in cursor.fetchall():
                source = self.db.get_kg_node(row["source_node_id"])
                target = self.db.get_kg_node(row["target_node_id"])

                if not source or not target:
                    continue

                if topic:
                    topic_lower = topic.lower()
                    relevant = any(topic_lower in (n.name + " " + n.description).lower()
                                  for n in [source, target])
                    if not relevant:
                        continue

                # Check if there's a resolution (a node that BUILDS_ON both)
                has_resolution = False
                with self.db._get_connection() as conn2:
                    cursor2 = conn2.cursor()
                    cursor2.execute("""
                        SELECT 1 FROM kg_edges e1
                        JOIN kg_edges e2 ON e1.source_node_id = e2.source_node_id
                        WHERE e1.target_node_id = ? AND e2.target_node_id = ?
                          AND e1.relation_type IN ('BUILDS_ON', 'EXTENDS', 'IMPROVES')
                          AND e2.relation_type IN ('BUILDS_ON', 'EXTENDS', 'IMPROVES')
                        LIMIT 1
                    """, (row["source_node_id"], row["target_node_id"]))
                    has_resolution = cursor2.fetchone() is not None

                if not has_resolution:
                    gaps.append({
                        "type": "contradiction",
                        "description": f"Contradiction between '{source.name}' and '{target.name}' "
                                      f"remains unresolved.",
                        "evidence": {
                            "source": {"id": source.id, "name": source.name,
                                      "papers": source.source_paper_ids},
                            "target": {"id": target.id, "name": target.name,
                                      "papers": target.source_paper_ids}
                        },
                        "related_nodes": [source.id, target.id]
                    })

        return gaps[:20]

    def detect_stale_directions(self, months: int = 12,
                                topic: Optional[str] = None) -> list[dict]:
        """Find future directions that were never followed up."""
        gaps = []
        cutoff = (datetime.now() - timedelta(days=months * 30)).isoformat()

        direction_nodes = self.db.get_kg_nodes_by_type("future_direction")

        for node in direction_nodes:
            # Check age
            if node.created_at and node.created_at > cutoff:
                continue  # Too recent

            # Check if anyone built on this direction
            edges = self.db.get_edges_for_node(node.id)
            has_followup = any(
                e.relation_type in ("BUILDS_ON", "EXTENDS", "IMPROVES")
                and e.target_node_id == node.id
                for e in edges
            )

            if not has_followup:
                if topic:
                    if topic.lower() not in (node.name + " " + node.description).lower():
                        continue

                age_str = node.created_at[:10] if node.created_at else "unknown"
                gaps.append({
                    "type": "stale_direction",
                    "description": f"Future direction '{node.name}' (from {age_str}) "
                                  f"has not been followed up on.",
                    "evidence": {
                        "direction": {"id": node.id, "name": node.name,
                                     "description": node.description},
                        "source_papers": node.source_paper_ids,
                        "age": age_str
                    },
                    "related_nodes": [node.id]
                })

        return gaps[:20]
