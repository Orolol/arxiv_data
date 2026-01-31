from fastapi import FastAPI, HTTPException, Query, Path
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel, Field
from typing import Optional
from pathlib import Path as FilePath

from config.settings import settings
from src.storage.database import Database
from src.embedders.embedder import Embedder

app = FastAPI(
    title="arXiv Knowledge Base API",
    description="API for searching and retrieving ML/LLM research papers from arXiv",
    version="0.1.0"
)

# Initialize services (lazy loading)
_db: Optional[Database] = None
_embedder: Optional[Embedder] = None


def get_db() -> Database:
    global _db
    if _db is None:
        _db = Database()
    return _db


def get_embedder() -> Embedder:
    global _embedder
    if _embedder is None:
        _embedder = Embedder()
    return _embedder


# Request/Response Models
class SearchQuery(BaseModel):
    query: str = Field(..., description="Search query")
    categories: Optional[list[str]] = Field(None, description="Filter by categories")
    date_from: Optional[str] = Field(None, description="Filter papers from date (YYYY-MM-DD)")
    date_to: Optional[str] = Field(None, description="Filter papers to date (YYYY-MM-DD)")
    limit: int = Field(10, ge=1, le=100, description="Maximum results")


class HybridSearchQuery(SearchQuery):
    vector_weight: float = Field(0.7, ge=0, le=1, description="Weight for vector search")


class PaperResponse(BaseModel):
    id: str
    title: str
    abstract: str
    authors: list[str]
    categories: list[str]
    primary_category: str
    published_date: str
    updated_date: Optional[str]
    doi: Optional[str]
    pdf_url: Optional[str]
    extraction_status: str
    embedding_status: str


class SearchResult(BaseModel):
    paper_id: str
    title: str
    content: str
    chunk_type: str
    authors: str
    primary_category: str
    published_date: str
    score: float


class FilterQuery(BaseModel):
    categories: Optional[list[str]] = None
    authors: Optional[list[str]] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    limit: int = Field(50, ge=1, le=500)


class StatsResponse(BaseModel):
    total_papers: int
    total_chunks: int
    by_extraction_status: dict
    by_embedding_status: dict
    by_category: dict


# Endpoints
@app.get("/")
async def root():
    """API root endpoint."""
    return {
        "name": "arXiv Knowledge Base API",
        "version": "0.1.0",
        "docs": "/docs"
    }


@app.post("/search", response_model=list[SearchResult])
async def semantic_search(query: SearchQuery):
    """
    Semantic search across papers using embeddings.

    Returns matching chunks with similarity scores.
    """
    embedder = get_embedder()

    results = embedder.search(
        query=query.query,
        limit=query.limit,
        categories=query.categories,
        date_from=query.date_from,
        date_to=query.date_to
    )

    return [
        SearchResult(
            paper_id=r["paper_id"],
            title=r["title"],
            content=r["content"],
            chunk_type=r["chunk_type"],
            authors=r["authors"],
            primary_category=r["primary_category"],
            published_date=r["published_date"],
            score=r["score"]
        )
        for r in results
    ]


@app.post("/search/hybrid", response_model=list[SearchResult])
async def hybrid_search(query: HybridSearchQuery):
    """
    Hybrid search combining semantic and full-text search.
    """
    embedder = get_embedder()

    results = embedder.search_hybrid(
        query=query.query,
        limit=query.limit,
        vector_weight=query.vector_weight
    )

    return [
        SearchResult(
            paper_id=r["paper_id"],
            title=r["title"],
            content=r["content"],
            chunk_type=r["chunk_type"],
            authors=r["authors"],
            primary_category=r["primary_category"],
            published_date=r["published_date"],
            score=r["score"]
        )
        for r in results
    ]


@app.get("/search/fulltext", response_model=list[PaperResponse])
async def fulltext_search(
    query: str = Query(..., description="Full-text search query"),
    limit: int = Query(20, ge=1, le=100)
):
    """
    Full-text search on paper titles and abstracts.
    """
    db = get_db()
    papers = db.search_fulltext(query, limit)

    return [_paper_to_response(p) for p in papers]


@app.get("/papers/{paper_id}", response_model=PaperResponse)
async def get_paper(paper_id: str = Path(..., description="arXiv paper ID")):
    """
    Get paper details by ID.
    """
    db = get_db()
    paper = db.get_paper(paper_id)

    if not paper:
        raise HTTPException(status_code=404, detail=f"Paper not found: {paper_id}")

    return _paper_to_response(paper)


@app.get("/papers/{paper_id}/chunks")
async def get_paper_chunks(paper_id: str = Path(..., description="arXiv paper ID")):
    """
    Get all text chunks for a paper.
    """
    db = get_db()
    chunks = db.get_chunks_by_paper(paper_id)

    if not chunks:
        raise HTTPException(status_code=404, detail=f"No chunks found for paper: {paper_id}")

    return [
        {
            "chunk_index": c.chunk_index,
            "chunk_type": c.chunk_type,
            "content": c.content,
            "token_count": c.token_count
        }
        for c in chunks
    ]


@app.get("/papers/{paper_id}/markdown", response_class=PlainTextResponse)
async def get_paper_markdown(paper_id: str = Path(..., description="arXiv paper ID")):
    """
    Get extracted markdown text for a paper.
    """
    db = get_db()
    paper = db.get_paper(paper_id)

    if not paper:
        raise HTTPException(status_code=404, detail=f"Paper not found: {paper_id}")

    if not paper.markdown_path:
        raise HTTPException(status_code=404, detail=f"Markdown not available for paper: {paper_id}")

    markdown_path = FilePath(paper.markdown_path)
    if not markdown_path.exists():
        raise HTTPException(status_code=404, detail=f"Markdown file not found")

    with open(markdown_path, "r", encoding="utf-8") as f:
        return f.read()


@app.get("/papers/{paper_id}/pdf")
async def get_paper_pdf(paper_id: str = Path(..., description="arXiv paper ID")):
    """
    Download the original PDF for a paper.
    """
    db = get_db()
    paper = db.get_paper(paper_id)

    if not paper:
        raise HTTPException(status_code=404, detail=f"Paper not found: {paper_id}")

    if not paper.pdf_path:
        raise HTTPException(status_code=404, detail=f"PDF not available for paper: {paper_id}")

    pdf_path = FilePath(paper.pdf_path)
    if not pdf_path.exists():
        raise HTTPException(status_code=404, detail=f"PDF file not found")

    return FileResponse(
        pdf_path,
        media_type="application/pdf",
        filename=f"{paper_id}.pdf"
    )


@app.get("/papers/{paper_id}/similar", response_model=list[dict])
async def get_similar_papers(
    paper_id: str = Path(..., description="arXiv paper ID"),
    limit: int = Query(10, ge=1, le=50)
):
    """
    Find papers similar to a given paper.
    """
    embedder = get_embedder()
    results = embedder.find_similar(paper_id, limit)

    return results


@app.post("/papers/filter", response_model=list[PaperResponse])
async def filter_papers(filters: FilterQuery):
    """
    Filter papers by metadata criteria.
    """
    db = get_db()
    papers = db.filter_papers(
        categories=filters.categories,
        date_from=filters.date_from,
        date_to=filters.date_to,
        limit=filters.limit
    )

    return [_paper_to_response(p) for p in papers]


@app.get("/recent", response_model=list[PaperResponse])
async def get_recent_papers(
    days: int = Query(7, ge=1, le=365, description="Number of days to look back"),
    categories: Optional[str] = Query(None, description="Comma-separated categories"),
    limit: int = Query(50, ge=1, le=500)
):
    """
    Get recently published papers.
    """
    db = get_db()
    category_list = categories.split(",") if categories else None
    papers = db.get_recent_papers(days, category_list, limit)

    return [_paper_to_response(p) for p in papers]


@app.get("/authors/{author_name}", response_model=list[PaperResponse])
async def search_by_author(
    author_name: str = Path(..., description="Author name (partial match)"),
    limit: int = Query(50, ge=1, le=200)
):
    """
    Find papers by author name.
    """
    db = get_db()
    papers = db.search_by_author(author_name, limit)

    return [_paper_to_response(p) for p in papers]


@app.get("/stats", response_model=StatsResponse)
async def get_stats():
    """
    Get database statistics.
    """
    db = get_db()
    stats = db.get_stats()

    return StatsResponse(
        total_papers=stats["total_papers"],
        total_chunks=stats["total_chunks"],
        by_extraction_status=stats["by_extraction_status"],
        by_embedding_status=stats["by_embedding_status"],
        by_category=stats["by_category"]
    )


@app.get("/health")
async def health_check():
    """
    Health check endpoint.
    """
    return {"status": "healthy"}


# Helper functions
def _paper_to_response(paper) -> PaperResponse:
    """Convert Paper dataclass to PaperResponse."""
    return PaperResponse(
        id=paper.id,
        title=paper.title,
        abstract=paper.abstract,
        authors=paper.authors,
        categories=paper.categories,
        primary_category=paper.primary_category,
        published_date=paper.published_date,
        updated_date=paper.updated_date,
        doi=paper.doi,
        pdf_url=paper.pdf_url,
        extraction_status=paper.extraction_status,
        embedding_status=paper.embedding_status
    )


# Run with: uvicorn src.api.main:app --reload
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "src.api.main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=True
    )
