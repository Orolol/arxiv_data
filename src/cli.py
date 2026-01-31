import typer
from rich.console import Console
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn
from rich.panel import Panel
from typing import Optional
from pathlib import Path

from config.settings import settings

app = typer.Typer(
    name="arxiv-kb",
    help="arXiv Knowledge Base CLI - Manage ML/LLM research papers"
)
console = Console()


@app.command()
def sync(
    days: int = typer.Option(30, "--days", "-d", help="Number of days to fetch"),
    max_papers: int = typer.Option(10000, "--max", "-m", help="Maximum papers to fetch"),
    no_pdf: bool = typer.Option(False, "--no-pdf", help="Skip PDF downloads"),
    incremental: bool = typer.Option(False, "--incremental", "-i", help="Only fetch new papers")
):
    """
    Sync papers from arXiv.

    Fetches papers from the last N days or incrementally since last sync.
    """
    from src.storage.database import Database
    from src.collectors.arxiv_fetcher import ArxivFetcher

    db = Database()
    fetcher = ArxivFetcher(db)

    console.print(Panel(f"[bold]arXiv Sync[/bold]\nCategories: {', '.join(settings.arxiv_categories)}"))

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        console=console
    ) as progress:
        if incremental:
            task = progress.add_task("Fetching incremental updates...", total=None)
            papers = list(fetcher.fetch_incremental(max_papers))
        else:
            task = progress.add_task(f"Fetching papers from last {days} days...", total=None)
            papers = list(fetcher.fetch_recent(days, max_papers))

        progress.update(task, completed=True, total=1)
        console.print(f"[green]Found {len(papers)} papers[/green]")

        if papers:
            task = progress.add_task("Saving to database...", total=len(papers))

            def callback(paper_id, status):
                progress.advance(task)

            stats = fetcher.sync_papers(papers, download_pdfs=not no_pdf, progress_callback=callback)

            console.print(f"\n[bold]Sync Results:[/bold]")
            console.print(f"  New: {stats['new']}")
            console.print(f"  Updated: {stats['updated']}")
            console.print(f"  Skipped: {stats['skipped']}")
            if not no_pdf:
                console.print(f"  PDFs downloaded: {stats['pdf_downloaded']}")
                console.print(f"  PDFs failed: {stats['pdf_failed']}")


@app.command()
def extract(
    paper_id: Optional[str] = typer.Argument(None, help="Specific paper ID to extract"),
    all_pending: bool = typer.Option(False, "--all", "-a", help="Extract all pending papers"),
    limit: int = typer.Option(100, "--limit", "-l", help="Max papers to extract")
):
    """
    Extract text from PDFs using Marker.
    """
    from src.storage.database import Database
    from src.extractors.pdf_extractor import PDFExtractor

    db = Database()
    extractor = PDFExtractor(db)

    if paper_id:
        console.print(f"Extracting paper: {paper_id}")
        result, chunks = extractor.process_paper(paper_id)
        if result and result.success:
            console.print(f"[green]Extracted {len(chunks)} chunks[/green]")
            console.print(f"Sections: {list(result.sections.keys())}")
        else:
            console.print(f"[red]Extraction failed: {result.error if result else 'Unknown error'}[/red]")
    elif all_pending:
        papers = db.get_papers_by_status(extraction_status="pending", limit=limit)
        paper_ids = [p.id for p in papers if p.pdf_path]

        if not paper_ids:
            console.print("[yellow]No pending papers to extract[/yellow]")
            return

        console.print(f"Extracting {len(paper_ids)} papers...")

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            console=console
        ) as progress:
            task = progress.add_task("Extracting...", total=len(paper_ids))

            def callback(pid, status):
                progress.advance(task)

            stats = extractor.batch_process(paper_ids, callback)

            console.print(f"\n[bold]Extraction Results:[/bold]")
            console.print(f"  Success: {stats['success']}")
            console.print(f"  Failed: {stats['failed']}")
            console.print(f"  Skipped: {stats['skipped']}")
    else:
        console.print("[yellow]Specify --paper-id or --all[/yellow]")


@app.command()
def embed(
    paper_id: Optional[str] = typer.Argument(None, help="Specific paper ID to embed"),
    all_pending: bool = typer.Option(False, "--all", "-a", help="Embed all extracted papers"),
    limit: int = typer.Option(100, "--limit", "-l", help="Max papers to embed")
):
    """
    Generate embeddings for papers.
    """
    from src.storage.database import Database
    from src.embedders.embedder import Embedder

    db = Database()
    embedder = Embedder(db=db)

    if paper_id:
        console.print(f"Embedding paper: {paper_id}")
        success = embedder.process_paper(paper_id)
        if success:
            console.print("[green]Embedding completed[/green]")
        else:
            console.print("[red]Embedding failed[/red]")
    elif all_pending:
        papers = db.get_papers_by_status(extraction_status="completed", embedding_status="pending", limit=limit)
        paper_ids = [p.id for p in papers]

        if not paper_ids:
            console.print("[yellow]No papers ready for embedding[/yellow]")
            return

        console.print(f"Embedding {len(paper_ids)} papers...")

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            console=console
        ) as progress:
            task = progress.add_task("Generating embeddings...", total=len(paper_ids))

            def callback(pid, status):
                progress.advance(task)

            stats = embedder.batch_process(paper_ids, callback)

            console.print(f"\n[bold]Embedding Results:[/bold]")
            console.print(f"  Success: {stats['success']}")
            console.print(f"  Failed: {stats['failed']}")
            console.print(f"  Skipped: {stats['skipped']}")
    else:
        console.print("[yellow]Specify paper-id or --all[/yellow]")


@app.command()
def search(
    query: str = typer.Argument(..., help="Search query"),
    limit: int = typer.Option(10, "--limit", "-l", help="Max results"),
    categories: Optional[str] = typer.Option(None, "--cat", "-c", help="Filter categories (comma-separated)"),
    fulltext: bool = typer.Option(False, "--fulltext", "-f", help="Use full-text search instead of semantic")
):
    """
    Search for papers.
    """
    from src.storage.database import Database
    from src.embedders.embedder import Embedder

    db = Database()

    if fulltext:
        console.print(f"[dim]Full-text search: {query}[/dim]\n")
        papers = db.search_fulltext(query, limit)

        if not papers:
            console.print("[yellow]No results found[/yellow]")
            return

        for p in papers:
            console.print(f"[bold]{p.title}[/bold]")
            console.print(f"  ID: {p.id} | {p.primary_category} | {p.published_date[:10] if p.published_date else 'N/A'}")
            console.print(f"  {p.abstract[:150]}...\n")
    else:
        console.print(f"[dim]Semantic search: {query}[/dim]\n")
        embedder = Embedder(db=db)
        category_list = categories.split(",") if categories else None

        results = embedder.search(query, limit=limit, categories=category_list)

        if not results:
            console.print("[yellow]No results found[/yellow]")
            return

        for r in results:
            console.print(f"[bold]{r['title']}[/bold]")
            console.print(f"  ID: {r['paper_id']} | {r['primary_category']} | Score: {r['score']:.3f}")
            console.print(f"  Section: {r['chunk_type']}")
            console.print(f"  {r['content'][:150]}...\n")


@app.command()
def stats():
    """
    Show database statistics.
    """
    from src.storage.database import Database

    db = Database()
    s = db.get_stats()

    table = Table(title="Knowledge Base Statistics")
    table.add_column("Metric", style="cyan")
    table.add_column("Value", style="green")

    table.add_row("Total Papers", str(s["total_papers"]))
    table.add_row("Total Chunks", str(s["total_chunks"]))

    console.print(table)

    # Extraction status
    ext_table = Table(title="Extraction Status")
    ext_table.add_column("Status")
    ext_table.add_column("Count")
    for status, count in s["by_extraction_status"].items():
        ext_table.add_row(status, str(count))
    console.print(ext_table)

    # Embedding status
    emb_table = Table(title="Embedding Status")
    emb_table.add_column("Status")
    emb_table.add_column("Count")
    for status, count in s["by_embedding_status"].items():
        emb_table.add_row(status, str(count))
    console.print(emb_table)

    # Categories (top 10)
    cat_table = Table(title="Top Categories")
    cat_table.add_column("Category")
    cat_table.add_column("Count")
    for cat, count in list(s["by_category"].items())[:10]:
        cat_table.add_row(cat, str(count))
    console.print(cat_table)


@app.command()
def paper(
    paper_id: str = typer.Argument(..., help="arXiv paper ID")
):
    """
    Show details for a specific paper.
    """
    from src.storage.database import Database

    db = Database()
    p = db.get_paper(paper_id)

    if not p:
        console.print(f"[red]Paper not found: {paper_id}[/red]")
        return

    console.print(Panel(f"[bold]{p.title}[/bold]", title=f"arXiv:{p.id}"))
    console.print(f"[dim]Authors:[/dim] {', '.join(p.authors)}")
    console.print(f"[dim]Categories:[/dim] {', '.join(p.categories)}")
    console.print(f"[dim]Published:[/dim] {p.published_date}")
    console.print(f"[dim]Extraction:[/dim] {p.extraction_status} | [dim]Embedding:[/dim] {p.embedding_status}")
    console.print(f"\n[bold]Abstract[/bold]\n{p.abstract}")


@app.command()
def serve(
    host: str = typer.Option("0.0.0.0", "--host", "-h", help="Host to bind"),
    port: int = typer.Option(8000, "--port", "-p", help="Port to bind"),
    reload: bool = typer.Option(False, "--reload", "-r", help="Enable auto-reload")
):
    """
    Start the FastAPI server.
    """
    import uvicorn
    console.print(f"Starting API server on {host}:{port}")
    uvicorn.run("src.api.main:app", host=host, port=port, reload=reload)


@app.command()
def mcp():
    """
    Start the MCP server for Claude integration.
    """
    from src.mcp.server import main as mcp_main
    console.print("Starting MCP server...")
    mcp_main()


@app.command()
def pipeline(
    days: int = typer.Option(7, "--days", "-d", help="Days to fetch"),
    limit: int = typer.Option(100, "--limit", "-l", help="Max papers"),
    skip_extract: bool = typer.Option(False, "--skip-extract", help="Skip extraction"),
    skip_embed: bool = typer.Option(False, "--skip-embed", help="Skip embedding")
):
    """
    Run the full pipeline: sync → extract → embed.
    """
    from src.storage.database import Database
    from src.collectors.arxiv_fetcher import ArxivFetcher
    from src.extractors.pdf_extractor import PDFExtractor
    from src.embedders.embedder import Embedder

    db = Database()

    console.print(Panel("[bold]Full Pipeline[/bold]"))

    # Step 1: Sync
    console.print("\n[bold cyan]Step 1: Syncing from arXiv[/bold cyan]")
    fetcher = ArxivFetcher(db)
    papers = list(fetcher.fetch_recent(days, limit))
    console.print(f"Found {len(papers)} papers")

    if papers:
        stats = fetcher.sync_papers(papers, download_pdfs=True)
        console.print(f"  Saved: {stats['new']} new, {stats['updated']} updated")

    # Step 2: Extract
    if not skip_extract:
        console.print("\n[bold cyan]Step 2: Extracting PDFs[/bold cyan]")
        extractor = PDFExtractor(db)
        pending = db.get_papers_by_status(extraction_status="pending", limit=limit)
        paper_ids = [p.id for p in pending if p.pdf_path]

        if paper_ids:
            console.print(f"Extracting {len(paper_ids)} papers...")
            stats = extractor.batch_process(paper_ids)
            console.print(f"  Success: {stats['success']}, Failed: {stats['failed']}")
        else:
            console.print("  No papers to extract")

    # Step 3: Embed
    if not skip_embed:
        console.print("\n[bold cyan]Step 3: Generating Embeddings[/bold cyan]")
        embedder = Embedder(db=db)
        extracted = db.get_papers_by_status(extraction_status="completed", embedding_status="pending", limit=limit)
        paper_ids = [p.id for p in extracted]

        if paper_ids:
            console.print(f"Embedding {len(paper_ids)} papers...")
            stats = embedder.batch_process(paper_ids)
            console.print(f"  Success: {stats['success']}, Failed: {stats['failed']}")
        else:
            console.print("  No papers to embed")

    console.print("\n[bold green]Pipeline complete![/bold green]")

    # Show stats
    s = db.get_stats()
    console.print(f"\nTotal papers: {s['total_papers']}, Chunks: {s['total_chunks']}")


if __name__ == "__main__":
    app()
