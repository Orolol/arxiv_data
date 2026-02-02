#!/usr/bin/env python3
"""Batch reprocessing script for knowledge graph extraction with parallel support."""

import argparse
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from tqdm import tqdm

from src.storage.database import Database
from src.storage.vector_store import VectorStore
from src.embedders.embedder import Embedder
from src.services.kg_service import KGService
from src.services.cluster_service import ClusterService

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# Thread-local storage for per-thread KGService instances
_thread_local = threading.local()


def _get_kg_service():
    """Get or create a thread-local KGService instance."""
    if not hasattr(_thread_local, "kg_service"):
        db = Database()
        vs = VectorStore()
        embedder = Embedder()
        _thread_local.kg_service = KGService(db=db, vector_store=vs, embedder=embedder)
    return _thread_local.kg_service


def process_paper(paper_id: str) -> dict:
    """Process a single paper through KG extraction (thread-safe)."""
    kg_service = _get_kg_service()
    try:
        result = kg_service.build_from_paper(paper_id)
        return {"paper_id": paper_id, **result}
    except Exception as e:
        logger.error(f"Failed to process paper {paper_id}: {e}")
        return {"paper_id": paper_id, "status": "failed", "error": str(e)}


def main():
    parser = argparse.ArgumentParser(description="Batch reprocess knowledge graph extraction")
    parser.add_argument("--limit", type=int, default=0, help="Max papers to process (0 = unlimited)")
    parser.add_argument("--workers", type=int, default=4, help="Number of parallel workers")
    parser.add_argument("--cluster", action="store_true", help="Also run clustering after extraction")
    parser.add_argument("--cluster-only", action="store_true", help="Skip extraction, only run clustering")
    parser.add_argument("--cluster-threshold", type=float, default=0.5, help="Distance threshold for clustering")
    args = parser.parse_args()

    db = Database()

    processed = 0
    failed = 0

    if not args.cluster_only:
        limit = args.limit if args.limit > 0 else 999999
        papers = db.get_papers_by_kg_status("pending", limit=limit, require_extracted=True)
        total = len(papers)
        paper_ids = [p.id for p in papers]

        logger.info(f"Found {total} papers to process with {args.workers} workers")

        with ThreadPoolExecutor(max_workers=args.workers) as executor:
            futures = {executor.submit(process_paper, pid): pid for pid in paper_ids}
            with tqdm(total=total, desc="KG extraction") as pbar:
                for future in as_completed(futures):
                    result = future.result()
                    if result.get("status") == "completed":
                        nodes = result.get("nodes_created", 0) + result.get("nodes_merged", 0)
                        edges = result.get("edges_created", 0)
                        pbar.set_postfix(last=result["paper_id"][:12], n=nodes, e=edges)
                        processed += 1
                    else:
                        failed += 1
                    pbar.update(1)

        print(f"\n--- Extraction Summary ---")
        print(f"Total papers: {total}")
        print(f"Processed:    {processed}")
        print(f"Failed:       {failed}")

    if args.cluster or args.cluster_only:
        logger.info("Running clustering...")
        cluster_service = ClusterService(db)
        cluster_ids = cluster_service.cluster_nodes(distance_threshold=args.cluster_threshold)
        logger.info(f"Created {len(cluster_ids)} clusters")
        cluster_service.refresh_stale_summaries()
        print(f"Clustering:   {len(cluster_ids)} clusters created/updated")


if __name__ == "__main__":
    main()
