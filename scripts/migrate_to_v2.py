#!/usr/bin/env python3
"""
Migration script for upgrading to hierarchical chunking (v2).

This script:
1. Creates the new chunks_v2 table in SQLite
2. Creates the enriched_paper_chunks table in LanceDB
3. Re-processes existing papers with hierarchical chunking
4. Generates embeddings for the new enriched chunks

Usage:
    python scripts/migrate_to_v2.py --help
    python scripts/migrate_to_v2.py status          # Check migration status
    python scripts/migrate_to_v2.py init            # Initialize new tables
    python scripts/migrate_to_v2.py migrate         # Run full migration
    python scripts/migrate_to_v2.py migrate --limit 100  # Migrate 100 papers
    python scripts/migrate_to_v2.py migrate --paper-id 2401.12345  # Migrate single paper
"""

import sys
import argparse
import logging
from pathlib import Path
from datetime import datetime
from dataclasses import asdict

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn
from rich.table import Table

from config.settings import settings
from src.storage.database import Database, EnrichedChunk
from src.storage.vector_store import VectorStore
from src.extractors.pdf_extractor import PDFExtractor
from src.embedders.embedder import Embedder

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
console = Console()


def check_status(db: Database, vector_store: VectorStore):
    """Check current migration status."""
    stats = db.get_stats()
    vs_stats = vector_store.get_stats()

    table = Table(title="Migration Status")
    table.add_column("Metric", style="cyan")
    table.add_column("Legacy (v1)", style="yellow")
    table.add_column("Enriched (v2)", style="green")

    table.add_row("Total Papers", str(stats["total_papers"]), "-")
    table.add_row("Total Chunks", str(stats["total_chunks"]), str(stats.get("total_enriched_chunks", 0)))

    # Chunk level breakdown
    by_level = stats.get("by_chunk_level", {})
    table.add_row("- Summary Chunks", "-", str(by_level.get("summary", 0)))
    table.add_row("- Section Chunks", "-", str(by_level.get("section", 0)))
    table.add_row("- Atomic Chunks", "-", str(by_level.get("atomic", 0)))

    # Contribution type breakdown
    by_contrib = stats.get("by_contribution_type", {})
    table.add_row("Core Contributions", "-", str(by_contrib.get("core", 0)))
    table.add_row("Comparisons", "-", str(by_contrib.get("comparison", 0)))
    table.add_row("Key Results", "-", str(stats.get("key_results_count", 0)))

    # Embedding status
    v2_emb = stats.get("chunks_v2_embedding_status", {})
    table.add_row("Embeddings Pending", "-", str(v2_emb.get("pending", 0)))
    table.add_row("Embeddings Completed", "-", str(v2_emb.get("completed", 0)))

    # Vector store stats
    enriched_vs = vs_stats.get("enriched_chunks", {})
    table.add_row("Vector Store (v1)", str(vs_stats["total_chunks"]), "-")
    table.add_row("Vector Store (v2)", "-", str(enriched_vs.get("total", 0)))

    console.print(table)

    # Calculate migration progress
    total_papers = stats["total_papers"]
    papers_with_v2 = enriched_vs.get("unique_papers", 0)

    if total_papers > 0:
        progress_pct = (papers_with_v2 / total_papers) * 100
        console.print(f"\n[bold]Migration Progress:[/bold] {papers_with_v2}/{total_papers} papers ({progress_pct:.1f}%)")
    else:
        console.print("\n[yellow]No papers in database yet.[/yellow]")


def init_tables(db: Database, vector_store: VectorStore):
    """Initialize new tables for v2 schema."""
    console.print("[bold]Initializing v2 tables...[/bold]")

    # Database tables are auto-created in __init__
    # Just verify they exist
    with db._get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='chunks_v2'")
        if cursor.fetchone():
            console.print("[green]✓[/green] chunks_v2 table exists")
        else:
            console.print("[red]✗[/red] chunks_v2 table missing")

    # Vector store enriched table
    if vector_store.TABLE_NAME_V2 in vector_store.db.table_names():
        console.print("[green]✓[/green] enriched_paper_chunks table exists")
    else:
        console.print("[red]✗[/red] enriched_paper_chunks table missing")

    console.print("\n[green]Initialization complete![/green]")


def migrate_papers(
    db: Database,
    vector_store: VectorStore,
    extractor: PDFExtractor,
    embedder: Embedder,
    paper_ids: list[str] = None,
    limit: int = None,
    skip_existing: bool = True
):
    """Migrate papers to v2 chunking."""
    # Get papers to migrate
    if paper_ids:
        papers_to_migrate = paper_ids
    else:
        # Get all papers with completed extraction
        papers = db.get_papers_by_status(extraction_status="completed", limit=limit or 100000)
        papers_to_migrate = [p.id for p in papers]

    if not papers_to_migrate:
        console.print("[yellow]No papers to migrate.[/yellow]")
        return

    # Filter out already migrated if skip_existing
    if skip_existing:
        migrated = set()
        for paper_id in papers_to_migrate:
            chunks = db.get_enriched_chunks_by_paper(paper_id)
            if chunks:
                migrated.add(paper_id)
        papers_to_migrate = [p for p in papers_to_migrate if p not in migrated]
        console.print(f"[dim]Skipping {len(migrated)} already migrated papers[/dim]")

    if limit:
        papers_to_migrate = papers_to_migrate[:limit]

    if not papers_to_migrate:
        console.print("[green]All papers already migrated![/green]")
        return

    console.print(f"\n[bold]Migrating {len(papers_to_migrate)} papers to v2...[/bold]\n")

    stats = {
        "success": 0,
        "failed": 0,
        "chunks_created": 0,
        "embeddings_created": 0
    }

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        console=console
    ) as progress:
        task = progress.add_task("Processing papers...", total=len(papers_to_migrate))

        for paper_id in papers_to_migrate:
            progress.update(task, description=f"Processing {paper_id}...")

            try:
                # Get paper
                paper = db.get_paper(paper_id)
                if not paper or not paper.markdown_path:
                    stats["failed"] += 1
                    progress.advance(task)
                    continue

                # Re-read markdown if available (faster than re-extracting PDF)
                markdown_path = Path(paper.markdown_path)
                if markdown_path.exists():
                    with open(markdown_path, "r", encoding="utf-8") as f:
                        markdown_text = f.read()

                    # Parse sections and create extraction result
                    from src.extractors.pdf_extractor import ExtractionResult
                    sections = extractor._parse_sections(markdown_text)

                    result = ExtractionResult(
                        paper_id=paper_id,
                        markdown=markdown_text,
                        sections=sections,
                        metadata={},
                        success=True
                    )

                    # Create hierarchical chunks
                    chunks = extractor.create_hierarchical_chunks(result, paper)

                    if chunks:
                        # Save to database
                        db.delete_enriched_chunks_by_paper(paper_id)
                        db.insert_enriched_chunks(chunks)
                        stats["chunks_created"] += len(chunks)

                        # Generate embeddings
                        chunk_dicts = [asdict(c) for c in chunks]
                        texts = [c.content for c in chunks]

                        embeddings = embedder.embed_texts(texts, show_progress=False)

                        # Add to vector store
                        paper_metadata = {
                            "id": paper.id,
                            "title": paper.title,
                            "authors": paper.authors,
                            "primary_category": paper.primary_category,
                            "published_date": paper.published_date
                        }

                        vector_store.delete_enriched_paper_chunks(paper_id)
                        vector_store.add_enriched_chunks(chunk_dicts, embeddings, paper_metadata)
                        stats["embeddings_created"] += len(chunks)

                        # Update embedding status in DB
                        for chunk in chunks:
                            db.update_enriched_chunk_embedding(
                                chunk.id,
                                f"vec_{chunk.id}",
                                "completed"
                            )

                        stats["success"] += 1
                else:
                    stats["failed"] += 1

            except Exception as e:
                logger.error(f"Error migrating {paper_id}: {e}")
                stats["failed"] += 1

            progress.advance(task)

    # Print summary
    console.print("\n[bold]Migration Complete![/bold]")
    table = Table(title="Migration Results")
    table.add_column("Metric", style="cyan")
    table.add_column("Count", style="green")

    table.add_row("Papers Migrated", str(stats["success"]))
    table.add_row("Papers Failed", str(stats["failed"]))
    table.add_row("Chunks Created", str(stats["chunks_created"]))
    table.add_row("Embeddings Created", str(stats["embeddings_created"]))

    console.print(table)


def main():
    parser = argparse.ArgumentParser(
        description="Migrate arXiv knowledge base to v2 hierarchical chunking"
    )
    subparsers = parser.add_subparsers(dest="command", help="Command to run")

    # Status command
    status_parser = subparsers.add_parser("status", help="Check migration status")

    # Init command
    init_parser = subparsers.add_parser("init", help="Initialize v2 tables")

    # Migrate command
    migrate_parser = subparsers.add_parser("migrate", help="Run migration")
    migrate_parser.add_argument(
        "--limit", type=int, default=None,
        help="Maximum number of papers to migrate"
    )
    migrate_parser.add_argument(
        "--paper-id", type=str, default=None,
        help="Migrate a specific paper by ID"
    )
    migrate_parser.add_argument(
        "--no-skip", action="store_true",
        help="Re-migrate papers even if already done"
    )

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return

    # Initialize services
    console.print("[dim]Initializing services...[/dim]")
    db = Database()
    vector_store = VectorStore()

    if args.command == "status":
        check_status(db, vector_store)

    elif args.command == "init":
        init_tables(db, vector_store)

    elif args.command == "migrate":
        extractor = PDFExtractor(db=db)
        embedder = Embedder()

        paper_ids = [args.paper_id] if args.paper_id else None

        migrate_papers(
            db=db,
            vector_store=vector_store,
            extractor=extractor,
            embedder=embedder,
            paper_ids=paper_ids,
            limit=args.limit,
            skip_existing=not args.no_skip
        )


if __name__ == "__main__":
    main()
