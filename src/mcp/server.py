from fastmcp import FastMCP
from typing import Optional
from pathlib import Path
import json

from src.storage.database import Database
from src.embedders.embedder import Embedder
from src.storage.vector_store import VectorStore

# Initialize MCP server
mcp = FastMCP(
    name="arxiv-knowledge-base",
    instructions="Knowledge base for ML/LLM research papers from arXiv. Use the search tools to find papers, benchmark results, and research innovations."
)

# Lazy-loaded services
_db: Optional[Database] = None
_embedder: Optional[Embedder] = None
_vector_store: Optional[VectorStore] = None

from src.services.kg_service import KGService
from src.services.cluster_service import ClusterService
from src.services.gap_detector import GapDetector

_kg_service: Optional[KGService] = None
_cluster_service: Optional[ClusterService] = None
_gap_detector: Optional[GapDetector] = None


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


def get_vector_store() -> VectorStore:
    global _vector_store
    if _vector_store is None:
        _vector_store = VectorStore()
    return _vector_store


def get_kg_service() -> KGService:
    global _kg_service
    if _kg_service is None:
        _kg_service = KGService(get_db(), get_vector_store(), get_embedder())
    return _kg_service


def get_cluster_service() -> ClusterService:
    global _cluster_service
    if _cluster_service is None:
        _cluster_service = ClusterService(get_db(), get_vector_store(), embedder=get_embedder())
    return _cluster_service


def get_gap_detector() -> GapDetector:
    global _gap_detector
    if _gap_detector is None:
        _gap_detector = GapDetector(get_db(), get_embedder(), get_vector_store())
    return _gap_detector


@mcp.tool()
def search_papers(
    query: str,
    categories: Optional[str] = None,
    limit: int = 10
) -> str:
    """
    Search for ML/AI research papers in the knowledge base.

    Args:
        query: Natural language search query (e.g., "transformer attention mechanisms")
        categories: Comma-separated category filter (e.g., "cs.LG,cs.CL")
        limit: Maximum number of results (default: 10)

    Returns:
        Formatted list of matching papers with titles, abstracts, and arXiv IDs
    """
    embedder = get_embedder()
    db = get_db()
    category_list = categories.split(",") if categories else None

    results = embedder.search(
        query=query,
        limit=limit,
        categories=category_list
    )

    if not results:
        return "No papers found matching your query."

    output = []
    for r in results:
        output.append(f"""
**{r['title']}**
- arXiv ID: {r['paper_id']}
- Category: {r['primary_category']}
- Date: {r['published_date'][:10] if r['published_date'] else 'Unknown'}
- Authors: {r['authors'][:100]}{'...' if len(r['authors']) > 100 else ''}
- Relevance: {r['score']:.3f}
- Excerpt: {r['content'][:300]}...
""")

    # Add completeness indicator
    stats = db.get_stats()
    total = stats["total_papers"]
    extracted = stats["by_extraction_status"].get("completed", 0)
    embedded = stats["by_embedding_status"].get("completed", 0)
    output.append(f"\n---\n*Completeness: {extracted}/{total} papers extracted ({round(extracted/total*100,1) if total else 0}%), {embedded}/{total} embedded ({round(embedded/total*100,1) if total else 0}%)*")

    return "\n---\n".join(output)


@mcp.tool()
def get_paper_details(
    paper_id: str,
    include_full_text: bool = False
) -> str:
    """
    Get detailed information about a specific paper.

    Args:
        paper_id: arXiv paper ID (e.g., "2401.12345")
        include_full_text: Whether to include the extracted full text

    Returns:
        Paper metadata and optionally full text content
    """
    db = get_db()
    paper = db.get_paper(paper_id)

    if not paper:
        return f"Paper not found: {paper_id}"

    output = f"""
# {paper.title}

**arXiv ID:** {paper.id}
**Published:** {paper.published_date[:10] if paper.published_date else 'Unknown'}
**Categories:** {', '.join(paper.categories)}
**Authors:** {', '.join(paper.authors)}

## Abstract
{paper.abstract}

**DOI:** {paper.doi or 'N/A'}
**PDF URL:** {paper.pdf_url or 'N/A'}
"""

    if include_full_text and paper.markdown_path:
        markdown_path = Path(paper.markdown_path)
        if markdown_path.exists():
            with open(markdown_path, "r", encoding="utf-8") as f:
                content = f.read()
                # Limit content length for context window
                if len(content) > 15000:
                    content = content[:15000] + "\n\n... [Content truncated]"
                output += f"\n## Full Text\n{content}"

    return output


@mcp.tool()
def find_similar_papers(
    paper_id: str,
    limit: int = 5
) -> str:
    """
    Find papers similar to a given paper.

    Args:
        paper_id: Reference paper arXiv ID (e.g., "2401.12345")
        limit: Number of similar papers to return (default: 5)

    Returns:
        List of similar papers with similarity scores
    """
    embedder = get_embedder()
    results = embedder.find_similar(paper_id, limit)

    if not results:
        return f"No similar papers found for {paper_id}. The paper may not be in the knowledge base."

    output = [f"Papers similar to {paper_id}:\n"]

    for r in results:
        output.append(f"""
**{r['title']}**
- arXiv ID: {r['paper_id']}
- Category: {r['primary_category']}
- Date: {r['published_date'][:10] if r['published_date'] else 'Unknown'}
- Similarity: {1 - r['score']:.3f}
""")

    return "\n".join(output)


@mcp.tool()
def search_by_author(
    author_name: str,
    limit: int = 20
) -> str:
    """
    Find all papers by a specific author.

    Args:
        author_name: Author name (partial match supported)
        limit: Maximum results (default: 20)

    Returns:
        List of papers by the author
    """
    db = get_db()
    papers = db.search_by_author(author_name, limit)

    if not papers:
        return f"No papers found for author: {author_name}"

    output = [f"Papers by '{author_name}':\n"]

    for p in papers:
        output.append(f"""
- **{p.title}**
  - ID: {p.id} | Date: {p.published_date[:10] if p.published_date else 'Unknown'} | Category: {p.primary_category}
""")

    return "\n".join(output)


@mcp.tool()
def get_recent_papers(
    days: int = 7,
    categories: Optional[str] = None,
    limit: int = 20
) -> str:
    """
    Get recently published papers.

    Args:
        days: Number of days to look back (default: 7)
        categories: Comma-separated category filter (e.g., "cs.LG,cs.CL")
        limit: Maximum results (default: 20)

    Returns:
        List of recent papers sorted by date
    """
    db = get_db()
    category_list = categories.split(",") if categories else None
    papers = db.get_recent_papers(days, category_list, limit)

    if not papers:
        return f"No papers found in the last {days} days."

    output = [f"Recent papers (last {days} days):\n"]

    for p in papers:
        output.append(f"""
**{p.title}**
- ID: {p.id}
- Date: {p.published_date[:10] if p.published_date else 'Unknown'}
- Category: {p.primary_category}
- Abstract: {p.abstract[:200]}...
""")

    return "\n---\n".join(output)


@mcp.tool()
def fulltext_search(
    query: str,
    limit: int = 10
) -> str:
    """
    Full-text search on paper titles and abstracts.

    Use this for keyword-based searches when you need exact matches.

    Args:
        query: Search query (keywords)
        limit: Maximum results (default: 10)

    Returns:
        List of matching papers
    """
    db = get_db()
    papers = db.search_fulltext(query, limit)

    if not papers:
        return f"No papers found matching: {query}"

    output = [f"Full-text search results for '{query}':\n"]

    for p in papers:
        output.append(f"""
**{p.title}**
- ID: {p.id}
- Category: {p.primary_category}
- Date: {p.published_date[:10] if p.published_date else 'Unknown'}
- Abstract: {p.abstract[:300]}...
""")

    return "\n---\n".join(output)


@mcp.tool()
def get_paper_chunks(
    paper_id: str
) -> str:
    """
    Get all text chunks for a paper.

    Useful for getting the full extracted content in structured sections.

    Args:
        paper_id: arXiv paper ID

    Returns:
        All chunks with their section types
    """
    db = get_db()
    chunks = db.get_chunks_by_paper(paper_id)

    if not chunks:
        return f"No chunks found for paper: {paper_id}"

    output = [f"Text chunks for paper {paper_id}:\n"]

    for c in chunks:
        output.append(f"""
### {c.chunk_type} (chunk {c.chunk_index})
{c.content[:500]}{'...' if len(c.content) > 500 else ''}
""")

    return "\n".join(output)


@mcp.tool()
def get_knowledge_base_stats() -> str:
    """
    Get statistics about the knowledge base.

    Returns:
        Summary of papers, chunks, categories, and processing status
    """
    db = get_db()
    stats = db.get_stats()

    return f"""
# Knowledge Base Statistics

**Total Papers:** {stats['total_papers']}
**Total Chunks:** {stats['total_chunks']}

## By Extraction Status
{_format_dict(stats['by_extraction_status'])}

## By Embedding Status
{_format_dict(stats['by_embedding_status'])}

## By Category (Top 10)
{_format_dict(dict(list(stats['by_category'].items())[:10]))}
"""


def _format_dict(d: dict) -> str:
    """Format a dict as bullet points."""
    return "\n".join([f"- {k}: {v}" for k, v in d.items()])


# ======================================
# New Enriched Search Tools (v2)
# ======================================

@mcp.tool()
def search_model_results(
    model_name: str,
    benchmark: Optional[str] = None,
    include_baselines: bool = True,
    limit: int = 10
) -> str:
    """
    Find benchmark results for a specific model.

    Use this when you want to find performance metrics for a model like
    "DeltaNet", "BERT", "GPT-4", etc.

    Args:
        model_name: Name of the model to search for (e.g., "DeltaNet", "BERT")
        benchmark: Optional specific benchmark to filter by (e.g., "GLUE", "MMLU")
        include_baselines: Whether to include baseline comparisons
        limit: Maximum number of results (default: 10)

    Returns:
        Formatted results with metrics and benchmark scores
    """
    embedder = get_embedder()
    vector_store = get_vector_store()

    # Create query embedding for model + benchmark context
    query = f"{model_name} benchmark results"
    if benchmark:
        query += f" on {benchmark}"
    query_embedding = embedder.embed_query(query)

    # Search with model filter
    contribution_types = ["core", "comparison"] if include_baselines else ["core"]
    benchmarks_filter = [benchmark] if benchmark else None

    results = vector_store.search_enriched(
        query_embedding=query_embedding,
        limit=limit,
        models=[model_name],
        benchmarks=benchmarks_filter,
        contribution_types=contribution_types,
        key_results_only=False
    )

    if not results:
        return f"No benchmark results found for model: {model_name}"

    output = [f"# Benchmark Results for {model_name}\n"]

    for r in results:
        metrics_str = ""
        if r.get("metrics"):
            metrics_str = ", ".join([f"{k}: {v}" for k, v in r["metrics"].items()])

        benchmarks_str = ", ".join(r.get("benchmarks", [])) if r.get("benchmarks") else "N/A"
        models_str = ", ".join(r.get("models_mentioned", [])) if r.get("models_mentioned") else model_name

        output.append(f"""
**{r['title']}**
- Paper ID: {r['paper_id']}
- Models: {models_str}
- Benchmarks: {benchmarks_str}
- Metrics: {metrics_str or 'See content'}
- Type: {r['contribution_type']} {'⭐ Key Result' if r.get('is_key_result') else ''}
- Excerpt: {r['content'][:400]}{'...' if len(r['content']) > 400 else ''}
""")

    return "\n---\n".join(output)


@mcp.tool()
def find_innovations(
    topic: str,
    techniques: Optional[str] = None,
    days: int = 90,
    limit: int = 10
) -> str:
    """
    Find papers with core innovations on a topic.

    Use this to discover new methods, architectures, or techniques.
    Returns only core contributions, not papers that merely use or cite the topic.

    Args:
        topic: Topic to search for (e.g., "MoE", "attention mechanism", "scaling")
        techniques: Comma-separated techniques to filter by (e.g., "MoE,sparse attention")
        days: Limit to papers from last N days (default: 90)
        limit: Maximum number of results (default: 10)

    Returns:
        List of papers with core innovations on the topic
    """
    embedder = get_embedder()
    vector_store = get_vector_store()

    # Create query embedding
    query_embedding = embedder.embed_query(f"novel {topic} innovation contribution")

    # Parse techniques filter
    techniques_list = None
    if techniques:
        techniques_list = [t.strip() for t in techniques.split(",")]

    results = vector_store.search_innovations(
        topic_embedding=query_embedding,
        limit=limit,
        days=days,
        techniques=techniques_list
    )

    if not results:
        return f"No innovations found for topic: {topic}"

    output = [f"# Recent Innovations: {topic}\n"]
    output.append(f"*Papers with core contributions from the last {days} days*\n")

    for r in results:
        techniques_str = ", ".join(r.get("techniques", [])) if r.get("techniques") else "N/A"

        output.append(f"""
**{r['title']}**
- Paper ID: {r['paper_id']}
- Date: {r['published_date'][:10] if r['published_date'] else 'Unknown'}
- Category: {r['primary_category']}
- Techniques: {techniques_str}
- Type: {r['contribution_type']} {'⭐ Key Result' if r.get('is_key_result') else ''}
- Summary: {r['content'][:500]}{'...' if len(r['content']) > 500 else ''}
""")

    return "\n---\n".join(output)


@mcp.tool()
def compare_models(
    models: str,
    benchmark: Optional[str] = None,
    limit: int = 20
) -> str:
    """
    Compare benchmark results across multiple models.

    Use this to get a comparison view of how different models perform.

    Args:
        models: Comma-separated list of models (e.g., "BERT,RoBERTa,DeBERTa")
        benchmark: Optional specific benchmark (e.g., "GLUE", "MMLU")
        limit: Maximum results (default: 20)

    Returns:
        Comparison table with models and their benchmark results
    """
    vector_store = get_vector_store()

    model_list = [m.strip() for m in models.split(",")]

    results = vector_store.compare_models(
        model_names=model_list,
        benchmark_name=benchmark,
        limit=limit
    )

    if not results:
        return f"No comparison data found for models: {models}"

    output = [f"# Model Comparison: {', '.join(model_list)}\n"]
    if benchmark:
        output.append(f"*Filtered by benchmark: {benchmark}*\n")

    # Group by paper
    by_paper = {}
    for r in results:
        paper_id = r["paper_id"]
        if paper_id not in by_paper:
            by_paper[paper_id] = {
                "title": r["title"],
                "models": set(),
                "benchmarks": set(),
                "metrics": {},
                "content": r["content"]
            }
        by_paper[paper_id]["models"].update(r.get("models_mentioned", []))
        by_paper[paper_id]["benchmarks"].update(r.get("benchmarks", []))
        for k, v in r.get("metrics", {}).items():
            by_paper[paper_id]["metrics"][k] = v

    for paper_id, data in by_paper.items():
        models_found = [m for m in model_list if m in data["models"]]
        if models_found:
            output.append(f"""
**{data['title']}** ({paper_id})
- Models compared: {', '.join(models_found)}
- Benchmarks: {', '.join(data['benchmarks']) or 'N/A'}
- Metrics: {', '.join([f'{k}: {v}' for k, v in data['metrics'].items()]) or 'See paper'}
- Excerpt: {data['content'][:300]}...
""")

    return "\n---\n".join(output)


@mcp.tool()
def search_by_technique(
    technique: str,
    contribution_type: str = "core",
    limit: int = 10
) -> str:
    """
    Find papers that introduce or use a specific technique.

    Args:
        technique: Technique name (e.g., "MoE", "attention", "LoRA", "RLHF")
        contribution_type: Filter by contribution type: "core", "comparison", "all"
        limit: Maximum results (default: 10)

    Returns:
        Papers related to this technique
    """
    embedder = get_embedder()
    vector_store = get_vector_store()

    query_embedding = embedder.embed_query(f"{technique} method technique")

    contribution_types = None
    if contribution_type != "all":
        contribution_types = [contribution_type]

    results = vector_store.search_enriched(
        query_embedding=query_embedding,
        limit=limit,
        techniques=[technique],
        contribution_types=contribution_types
    )

    if not results:
        return f"No papers found for technique: {technique}"

    output = [f"# Papers using {technique}\n"]

    for r in results:
        output.append(f"""
**{r['title']}**
- Paper ID: {r['paper_id']}
- Type: {r['contribution_type']} {'⭐ Key Result' if r.get('is_key_result') else ''}
- Other techniques: {', '.join([t for t in r.get('techniques', []) if t.lower() != technique.lower()][:5]) or 'N/A'}
- Excerpt: {r['content'][:400]}...
""")

    return "\n---\n".join(output)


@mcp.tool()
def get_key_results(
    query: str,
    limit: int = 10
) -> str:
    """
    Find key results (state-of-the-art, significant improvements) related to a query.

    Use this when you want to find the most important/notable results on a topic.

    Args:
        query: Search query (e.g., "language model scaling", "vision transformer")
        limit: Maximum results (default: 10)

    Returns:
        Key results with metrics and significance
    """
    embedder = get_embedder()
    vector_store = get_vector_store()

    query_embedding = embedder.embed_query(query)

    results = vector_store.search_enriched(
        query_embedding=query_embedding,
        limit=limit,
        key_results_only=True
    )

    if not results:
        return f"No key results found for: {query}"

    output = [f"# Key Results: {query}\n"]
    output.append("*Papers with significant/state-of-the-art results*\n")

    for r in results:
        metrics_str = ", ".join([f"{k}: {v}" for k, v in r.get("metrics", {}).items()])
        benchmarks_str = ", ".join(r.get("benchmarks", []))

        output.append(f"""
**{r['title']}** ⭐
- Paper ID: {r['paper_id']}
- Benchmarks: {benchmarks_str or 'N/A'}
- Metrics: {metrics_str or 'See content'}
- Models: {', '.join(r.get('models_mentioned', [])) or 'N/A'}
- Result: {r['content'][:500]}...
""")

    return "\n---\n".join(output)


@mcp.tool()
def get_paper_entities(
    paper_id: str
) -> str:
    """
    Get all extracted entities from a paper (models, benchmarks, techniques, metrics).

    Use this to get a structured overview of what a paper discusses.

    Args:
        paper_id: arXiv paper ID (e.g., "2401.12345")

    Returns:
        Structured entity information for the paper
    """
    db = get_db()
    vector_store = get_vector_store()

    paper = db.get_paper(paper_id)
    if not paper:
        return f"Paper not found: {paper_id}"

    # Get enriched chunks
    chunks = vector_store.get_enriched_chunks_by_paper(paper_id)

    if not chunks:
        return f"No enriched data available for paper: {paper_id}. The paper may not have been processed with the new chunking system."

    # Aggregate entities
    all_models = set()
    all_benchmarks = set()
    all_techniques = set()
    all_metrics = {}
    key_results = []

    for chunk in chunks:
        all_models.update(chunk.get("models_mentioned", []))
        all_benchmarks.update(chunk.get("benchmarks", []))
        all_techniques.update(chunk.get("techniques", []))

        for k, v in chunk.get("metrics", {}).items():
            if k not in all_metrics:
                all_metrics[k] = []
            all_metrics[k].append(v)

        if chunk.get("is_key_result"):
            key_results.append(chunk["content"][:200])

    output = f"""
# Entity Summary: {paper.title}

**Paper ID:** {paper_id}
**Category:** {paper.primary_category}

## Models Mentioned
{', '.join(sorted(all_models)) or 'None detected'}

## Benchmarks
{', '.join(sorted(all_benchmarks)) or 'None detected'}

## Techniques
{', '.join(sorted(all_techniques)) or 'None detected'}

## Metrics Found
{_format_dict({k: f"{min(v):.2f} - {max(v):.2f}" if len(v) > 1 else f"{v[0]:.2f}" for k, v in all_metrics.items()}) if all_metrics else 'None detected'}

## Key Results ({len(key_results)} found)
"""

    for i, result in enumerate(key_results[:3], 1):
        output += f"\n{i}. {result}...\n"

    return output


@mcp.tool()
def advanced_search(
    query: str,
    models: Optional[str] = None,
    benchmarks: Optional[str] = None,
    techniques: Optional[str] = None,
    contribution_type: Optional[str] = None,
    chunk_level: Optional[str] = None,
    limit: int = 10
) -> str:
    """
    Advanced search with multiple filters for precise results.

    Args:
        query: Natural language search query
        models: Comma-separated models to filter by (e.g., "BERT,GPT-4")
        benchmarks: Comma-separated benchmarks (e.g., "GLUE,MMLU")
        techniques: Comma-separated techniques (e.g., "MoE,attention")
        contribution_type: Filter by: "core", "comparison", "baseline", "citation"
        chunk_level: Filter by: "summary", "section", "atomic"
        limit: Maximum results (default: 10)

    Returns:
        Filtered search results
    """
    embedder = get_embedder()
    vector_store = get_vector_store()

    query_embedding = embedder.embed_query(query)

    # Parse filters
    models_list = [m.strip() for m in models.split(",")] if models else None
    benchmarks_list = [b.strip() for b in benchmarks.split(",")] if benchmarks else None
    techniques_list = [t.strip() for t in techniques.split(",")] if techniques else None
    contribution_types = [contribution_type] if contribution_type else None
    chunk_levels = [chunk_level] if chunk_level else None

    results = vector_store.search_enriched(
        query_embedding=query_embedding,
        limit=limit,
        models=models_list,
        benchmarks=benchmarks_list,
        techniques=techniques_list,
        contribution_types=contribution_types,
        chunk_levels=chunk_levels
    )

    if not results:
        return "No results found with the specified filters."

    # Build filter summary
    filters_applied = []
    if models_list:
        filters_applied.append(f"Models: {', '.join(models_list)}")
    if benchmarks_list:
        filters_applied.append(f"Benchmarks: {', '.join(benchmarks_list)}")
    if techniques_list:
        filters_applied.append(f"Techniques: {', '.join(techniques_list)}")
    if contribution_type:
        filters_applied.append(f"Type: {contribution_type}")
    if chunk_level:
        filters_applied.append(f"Level: {chunk_level}")

    output = [f"# Search: {query}\n"]
    if filters_applied:
        output.append(f"*Filters: {' | '.join(filters_applied)}*\n")

    for r in results:
        output.append(f"""
**{r['title']}**
- Paper ID: {r['paper_id']}
- Level: {r['chunk_level']} | Type: {r['contribution_type']} {'⭐' if r.get('is_key_result') else ''}
- Relevance: {r['score']:.3f}
- Excerpt: {r['content'][:400]}...
""")

    return "\n---\n".join(output)


@mcp.tool()
def run_pipeline(
    operations: str = "sync,extract,embed",
    sync_days: int = 7,
    extract_limit: int = 100,
    embed_limit: int = 100
) -> str:
    """
    Run the knowledge base pipeline (sync, extract, embed).

    This orchestrates the full pipeline to fetch papers from arXiv,
    extract text from PDFs, and generate embeddings.

    Args:
        operations: Comma-separated operations to run (default: "sync,extract,embed")
        sync_days: Days to look back for sync operation (default: 7)
        extract_limit: Maximum papers to extract (default: 100)
        embed_limit: Maximum papers to embed (default: 100)

    Returns:
        Pipeline completion summary
    """
    from src.services.pipeline_service import PipelineService

    db = get_db()
    service = PipelineService(db)
    ops = [o.strip() for o in operations.split(",")]

    result = service.run(ops, sync_days, extract_limit, embed_limit)

    # Format output
    status = result.get("status", "unknown")
    operations_summary = []

    for op in result.get("operations", []):
        op_name = op.get("name")
        op_status = op.get("status")
        processed = op.get("processed", 0)
        total = op.get("total", 0)
        errors = op.get("errors", 0)

        operations_summary.append(
            f"- {op_name}: {op_status} ({processed}/{total} processed, {errors} errors)"
        )

    output = f"""
# Pipeline Completed

**Pipeline ID:** {service.pipeline_id}
**Status:** {status}

## Operations
{chr(10).join(operations_summary)}
"""

    if result.get("error"):
        output += f"\n**Error:** {result['error']}\n"

    return output


# ======================================
# Research Room Tools
# ======================================

@mcp.tool()
def create_research_item(agent_id: str, item_type: str, title: str, content: str,
                         parent_id: Optional[str] = None, tags: Optional[str] = None,
                         referenced_papers: Optional[str] = None) -> str:
    """Create a new research item (idea, critique, proposal, result, directive)."""
    from src.services.research_service import ResearchService
    db = get_db()
    service = ResearchService(db)
    tags_list = [t.strip() for t in tags.split(",")] if tags else None
    papers_list = [p.strip() for p in referenced_papers.split(",")] if referenced_papers else None
    result = service.create_item(agent_id=agent_id, item_type=item_type, title=title,
                                  content=content, parent_id=parent_id, tags=tags_list,
                                  referenced_papers=papers_list)
    item = result["item"]
    similar = result["similar_items"]
    output = f"Created {item.item_type}: {item.title} (ID: {item.id})\n"
    if similar:
        output += "\nSimilar existing items:\n"
        for s in similar[:3]:
            output += f"- {s['id']}: {s['content'][:100]}... (score: {s['score']:.3f})\n"
    return output


@mcp.tool()
def search_research_room(query: str, item_types: Optional[str] = None, limit: int = 10) -> str:
    """Semantic search over research room content."""
    from src.services.research_service import ResearchService
    db = get_db()
    service = ResearchService(db)
    types_list = [t.strip() for t in item_types.split(",")] if item_types else None
    results = service.search(query=query, item_types=types_list, limit=limit)
    if not results:
        return "No research items found."
    output = [f"Research room results for '{query}':\n"]
    for r in results:
        item = r["item"]
        output.append(f"**{item.title}** ({item.item_type})\n- ID: {item.id}\n- By: {item.author_agent_id}\n- Score: {r['score']:.3f}\n- {item.content[:200]}...\n")
    return "\n---\n".join(output)


@mcp.tool()
def get_research_thread(item_id: str) -> str:
    """Get a full discussion thread."""
    from src.services.research_service import ResearchService
    db = get_db()
    service = ResearchService(db)
    thread = service.get_thread(item_id)
    if not thread:
        return f"Thread not found: {item_id}"
    output = []
    for item in thread:
        depth = item.path.count("/")
        indent = "  " * depth
        output.append(f"{indent}**{item.title}** ({item.item_type} by {item.author_agent_id})\n{indent}{item.content[:300]}...\n")
    return "\n".join(output)


@mcp.tool()
def list_research_threads(limit: int = 20, sort: str = "recent") -> str:
    """List root-level research threads."""
    from src.services.research_service import ResearchService
    db = get_db()
    service = ResearchService(db)
    threads = service.list_threads(limit=limit, sort=sort)
    if not threads:
        return "No research threads found."
    output = ["Research threads:\n"]
    for t in threads:
        item = t["root_item"]
        output.append(f"**{item.title}** ({item.item_type})\n- ID: {item.id}\n- Replies: {t['reply_count']}\n- Last activity: {t['last_activity']}\n")
    return "\n---\n".join(output)


@mcp.tool()
def update_research_item(item_id: str, status: Optional[str] = None, tags: Optional[str] = None) -> str:
    """Update a research item's status or tags."""
    from src.services.research_service import ResearchService
    db = get_db()
    service = ResearchService(db)
    tags_list = [t.strip() for t in tags.split(",")] if tags else None
    item = service.update_item(item_id, status=status, tags=tags_list)
    if not item:
        return f"Item not found: {item_id}"
    return f"Updated {item.id}: status={item.status}, tags={item.tags}"


# ======================================
# Experiment Tools
# ======================================

@mcp.tool()
def create_experiment(agent_id: str, proposal_item_id: str, hypothesis: str,
                      methodology: str, config: Optional[str] = None) -> str:
    """Create a new experiment linked to a research proposal.

    Args:
        agent_id: ID of the agent creating the experiment
        proposal_item_id: ID of the proposal research item
        hypothesis: The hypothesis to test
        methodology: Description of the experimental methodology
        config: Optional JSON string of experiment configuration

    Returns:
        Created experiment details
    """
    from src.services.experiment_service import ExperimentService
    from src.services.research_service import ResearchService
    db = get_db()
    rs = ResearchService(db)
    service = ExperimentService(db, rs)
    config_dict = json.loads(config) if config else None
    try:
        experiment = service.create_experiment(agent_id=agent_id, proposal_item_id=proposal_item_id,
                                               hypothesis=hypothesis, methodology=methodology,
                                               config=config_dict)
        return f"Created experiment {experiment.id} (state: {experiment.state})\nHypothesis: {experiment.hypothesis}"
    except ValueError as e:
        return f"Error: {e}"


@mcp.tool()
def claim_experiment(experiment_id: str, agent_id: str) -> str:
    """Claim an experiment for execution.

    Args:
        experiment_id: ID of the experiment to claim
        agent_id: ID of the agent claiming the experiment

    Returns:
        Updated experiment details
    """
    from src.services.experiment_service import ExperimentService
    from src.services.research_service import ResearchService
    db = get_db()
    rs = ResearchService(db)
    service = ExperimentService(db, rs)
    try:
        experiment = service.claim_experiment(experiment_id, agent_id)
        return f"Claimed experiment {experiment.id} (state: {experiment.state}, claimed by: {experiment.claimed_by_agent_id})"
    except ValueError as e:
        return f"Error: {e}"


@mcp.tool()
def start_experiment(experiment_id: str, agent_id: str) -> str:
    """Start a claimed experiment.

    Args:
        experiment_id: ID of the experiment to start
        agent_id: ID of the agent starting the experiment

    Returns:
        Updated experiment details
    """
    from src.services.experiment_service import ExperimentService
    from src.services.research_service import ResearchService
    db = get_db()
    rs = ResearchService(db)
    service = ExperimentService(db, rs)
    try:
        experiment = service.start_experiment(experiment_id, agent_id)
        return f"Started experiment {experiment.id} (state: {experiment.state}, started at: {experiment.started_at})"
    except ValueError as e:
        return f"Error: {e}"


@mcp.tool()
def complete_experiment(experiment_id: str, agent_id: str, results_data: str,
                        conclusions: str) -> str:
    """Complete an experiment with results and conclusions.

    Args:
        experiment_id: ID of the experiment to complete
        agent_id: ID of the agent completing the experiment
        results_data: JSON string of results data
        conclusions: Text conclusions from the experiment

    Returns:
        Completed experiment details
    """
    from src.services.experiment_service import ExperimentService
    from src.services.research_service import ResearchService
    db = get_db()
    rs = ResearchService(db)
    service = ExperimentService(db, rs)
    try:
        results = json.loads(results_data)
        experiment = service.complete_experiment(experiment_id, agent_id, results, conclusions)
        return (f"Completed experiment {experiment.id} (state: {experiment.state})\n"
                f"Result item: {experiment.result_item_id}\nConclusions: {experiment.conclusions}")
    except (ValueError, json.JSONDecodeError) as e:
        return f"Error: {e}"


@mcp.tool()
def fail_experiment(experiment_id: str, agent_id: str, error_message: str) -> str:
    """Mark an experiment as failed.

    Args:
        experiment_id: ID of the experiment that failed
        agent_id: ID of the agent reporting the failure
        error_message: Description of the failure

    Returns:
        Updated experiment details
    """
    from src.services.experiment_service import ExperimentService
    from src.services.research_service import ResearchService
    db = get_db()
    rs = ResearchService(db)
    service = ExperimentService(db, rs)
    try:
        experiment = service.fail_experiment(experiment_id, agent_id, error_message)
        return f"Experiment {experiment.id} marked as failed (state: {experiment.state})"
    except ValueError as e:
        return f"Error: {e}"


@mcp.tool()
def list_experiments(state: Optional[str] = None, agent_id: Optional[str] = None,
                     limit: int = 20) -> str:
    """List experiments with optional filters.

    Args:
        state: Filter by state (proposed, claimed, in_progress, completed, failed)
        agent_id: Filter by claiming agent ID
        limit: Maximum results (default: 20)

    Returns:
        List of experiments
    """
    from src.services.experiment_service import ExperimentService
    from src.services.research_service import ResearchService
    db = get_db()
    rs = ResearchService(db)
    service = ExperimentService(db, rs)
    experiments, total = service.list_experiments(state=state, agent_id=agent_id, limit=limit)
    if not experiments:
        return "No experiments found."
    output = [f"Experiments ({total} total):\n"]
    for exp in experiments:
        output.append(
            f"**{exp.id}** [{exp.state}]\n"
            f"- Hypothesis: {exp.hypothesis[:100]}...\n"
            f"- Claimed by: {exp.claimed_by_agent_id or 'unclaimed'}\n"
            f"- Created: {exp.created_at}\n"
        )
    return "\n---\n".join(output)


@mcp.tool()
def get_experiment_details(experiment_id: str) -> str:
    """Get experiment details with full state history.

    Args:
        experiment_id: ID of the experiment

    Returns:
        Experiment details and state transition history
    """
    from src.services.experiment_service import ExperimentService
    from src.services.research_service import ResearchService
    db = get_db()
    rs = ResearchService(db)
    service = ExperimentService(db, rs)
    result = service.get_experiment_with_history(experiment_id)
    if not result:
        return f"Experiment not found: {experiment_id}"
    exp = result["experiment"]
    history = result["state_history"]
    output = (
        f"# Experiment: {exp.id}\n\n"
        f"**State:** {exp.state}\n"
        f"**Hypothesis:** {exp.hypothesis}\n"
        f"**Methodology:** {exp.methodology}\n"
        f"**Claimed by:** {exp.claimed_by_agent_id or 'unclaimed'}\n"
        f"**Proposal:** {exp.proposal_item_id}\n"
        f"**Result item:** {exp.result_item_id or 'N/A'}\n"
        f"**Created:** {exp.created_at}\n"
        f"**Started:** {exp.started_at or 'N/A'}\n"
        f"**Completed:** {exp.completed_at or 'N/A'}\n"
    )
    if exp.conclusions:
        output += f"\n**Conclusions:** {exp.conclusions}\n"
    if history:
        output += "\n## State History\n"
        for log in history:
            output += f"- {log.from_state or 'none'} -> {log.to_state} (by {log.agent_id}, {log.timestamp})\n"
    return output


# ======================================
# Knowledge Graph Tools
# ======================================


@mcp.tool()
def explore_domain(topic: str, limit: int = 5) -> str:
    """
    Explore a research domain by searching clusters and knowledge graph nodes.

    Args:
        topic: The research topic or domain to explore.
        limit: Maximum number of clusters and methods to return (default 5).

    Returns:
        Markdown-formatted overview with cluster summaries, key methods,
        open questions, and gap count.
    """
    embedder = get_embedder()
    vs = get_vector_store()
    kg = get_kg_service()
    gap_det = get_gap_detector()

    # Search clusters
    query_embedding = embedder.embed_query(topic)
    clusters = vs.search_kg_clusters(query_embedding, limit=limit)

    # Search method nodes
    methods = kg.search_nodes(topic, node_types=["method"], limit=limit)

    # Find gaps
    gaps = gap_det.find_gaps(topic=topic)

    output = f"# Domain Exploration: {topic}\n\n"

    # Clusters
    output += "## Research Clusters\n\n"
    if clusters:
        for c in clusters:
            output += f"### {c['name']}\n"
            if c.get("summary"):
                output += f"{c['summary']}\n\n"
    else:
        output += "_No clusters found for this topic._\n\n"

    # Key methods
    output += "## Key Methods\n\n"
    if methods:
        for m in methods:
            output += f"- **{m['name']}** ({m.get('node_type', 'method')}): {m.get('description', 'N/A')}\n"
    else:
        output += "_No methods found._\n"
    output += "\n"

    # Open questions from clusters
    output += "## Open Questions\n\n"
    has_questions = False
    for c in clusters:
        # Fetch full cluster from DB if it has open_questions
        cluster_obj = get_db().get_kg_cluster(c["id"]) if c.get("id") else None
        if cluster_obj and cluster_obj.open_questions:
            has_questions = True
            for q in cluster_obj.open_questions:
                output += f"- {q}\n"
    if not has_questions:
        output += "_No open questions found._\n"
    output += "\n"

    # Gap count
    output += f"## Research Gaps\n\n**{len(gaps)}** gaps detected for this topic.\n"

    return output


@mcp.tool()
def get_research_landscape(topic: str) -> str:
    """
    Get a comprehensive research landscape for a topic including clusters,
    key methods, key results, and research gaps.

    Args:
        topic: The research topic to analyze.

    Returns:
        Markdown-formatted comprehensive landscape report.
    """
    embedder = get_embedder()
    vs = get_vector_store()
    kg = get_kg_service()
    gap_det = get_gap_detector()

    query_embedding = embedder.embed_query(topic)
    clusters = vs.search_kg_clusters(query_embedding, limit=10)
    methods = kg.search_nodes(topic, node_types=["method"], limit=10)
    results = kg.search_nodes(topic, node_types=["result"], limit=10)
    gaps = gap_det.find_gaps(topic=topic)

    output = f"# Research Landscape: {topic}\n\n"

    # Clusters
    output += "## Research Clusters\n\n"
    if clusters:
        for c in clusters:
            output += f"### {c['name']}\n"
            if c.get("summary"):
                output += f"{c['summary']}\n"
            cluster_obj = get_db().get_kg_cluster(c["id"]) if c.get("id") else None
            if cluster_obj:
                if cluster_obj.key_findings:
                    output += "\n**Key Findings:**\n"
                    for f in cluster_obj.key_findings:
                        output += f"- {f}\n"
                if cluster_obj.open_questions:
                    output += "\n**Open Questions:**\n"
                    for q in cluster_obj.open_questions:
                        output += f"- {q}\n"
            output += "\n"
    else:
        output += "_No clusters found._\n\n"

    # Key methods
    output += "## Key Methods\n\n"
    if methods:
        for m in methods:
            output += f"- **{m['name']}**: {m.get('description', 'N/A')}\n"
    else:
        output += "_No methods found._\n"
    output += "\n"

    # Key results
    output += "## Key Results\n\n"
    if results:
        for r in results:
            output += f"- **{r['name']}**: {r.get('description', 'N/A')}\n"
    else:
        output += "_No results found._\n"
    output += "\n"

    # Gaps
    output += "## Research Gaps\n\n"
    if gaps:
        for g in gaps:
            output += f"- **{g.get('type', 'unknown')}**: {g.get('description', 'N/A')}\n"
    else:
        output += "_No gaps detected._\n"

    return output


@mcp.tool()
def get_knowledge_node(node_id: str) -> str:
    """
    Get detailed information about a knowledge graph node including its edges
    and neighbor nodes.

    Args:
        node_id: The unique identifier of the knowledge graph node.

    Returns:
        Markdown-formatted node details with name, type, description, aliases,
        source papers, and all edges with neighbor information.
    """
    kg = get_kg_service()
    result = kg.get_node_with_relations(node_id)

    if not result:
        return f"Node `{node_id}` not found."

    node = result["node"]
    edges = result["edges"]
    neighbors = result["neighbors"]

    neighbor_map = {n.id: n for n in neighbors}

    output = f"# {node.name}\n\n"
    output += f"- **Type:** {node.node_type}\n"
    output += f"- **ID:** {node.id}\n"
    output += f"- **Description:** {node.description}\n"

    if node.aliases:
        output += f"- **Aliases:** {', '.join(node.aliases)}\n"

    if node.source_paper_ids:
        output += f"- **Source Papers:** {', '.join(node.source_paper_ids)}\n"

    if node.properties:
        output += f"- **Properties:** {json.dumps(node.properties, indent=2)}\n"

    output += "\n## Edges\n\n"
    if edges:
        for edge in edges:
            if edge.source_node_id == node_id:
                target = neighbor_map.get(edge.target_node_id)
                target_name = target.name if target else edge.target_node_id
                output += f"- **{edge.relation_type}** -> {target_name} (confidence: {edge.confidence:.2f})\n"
                if edge.description:
                    output += f"  _{edge.description}_\n"
            else:
                source = neighbor_map.get(edge.source_node_id)
                source_name = source.name if source else edge.source_node_id
                output += f"- {source_name} **{edge.relation_type}** -> this node (confidence: {edge.confidence:.2f})\n"
                if edge.description:
                    output += f"  _{edge.description}_\n"
    else:
        output += "_No edges found._\n"

    return output


@mcp.tool()
def traverse_graph(
    start_node_id: str,
    relation_types: Optional[str] = None,
    max_depth: int = 2
) -> str:
    """
    Traverse the knowledge graph starting from a node, following edges up to a
    given depth.

    Args:
        start_node_id: The ID of the node to start traversal from.
        relation_types: Optional comma-separated relation types to filter
            (e.g. "IMPROVES,USES,EXTENDS"). If None, all relation types are followed.
        max_depth: Maximum traversal depth (default 2).

    Returns:
        Markdown-formatted traversal results showing connected nodes at each depth
        level and the edges between them.
    """
    kg = get_kg_service()

    parsed_types = None
    if relation_types:
        parsed_types = [t.strip() for t in relation_types.split(",") if t.strip()]

    result = kg.traverse(start_node_id, relation_types=parsed_types, max_depth=max_depth)
    nodes = result.get("nodes", [])
    edges = result.get("edges", [])

    if not nodes:
        return f"No nodes found starting from `{start_node_id}`."

    # Group nodes by depth
    by_depth: dict[int, list] = {}
    node_map: dict[str, str] = {}
    for item in nodes:
        d = item["depth"]
        n = item["node"]
        by_depth.setdefault(d, []).append(n)
        node_map[n.id] = n.name

    output = f"# Graph Traversal from `{start_node_id}`\n\n"

    for depth in sorted(by_depth.keys()):
        output += f"## Depth {depth}\n\n"
        for n in by_depth[depth]:
            output += f"- **{n.name}** ({n.node_type}) - {n.description[:100] if n.description else 'N/A'}\n"
        output += "\n"

    output += "## Edges\n\n"
    if edges:
        for edge in edges:
            src = node_map.get(edge.source_node_id, edge.source_node_id)
            tgt = node_map.get(edge.target_node_id, edge.target_node_id)
            output += f"- {src} **{edge.relation_type}** -> {tgt} (confidence: {edge.confidence:.2f})\n"
    else:
        output += "_No edges in traversal._\n"

    return output


@mcp.tool()
def find_gaps(
    topic: Optional[str] = None,
    gap_types: Optional[str] = None
) -> str:
    """
    Detect research gaps in the knowledge graph.

    Args:
        topic: Optional topic to focus gap detection on.
        gap_types: Optional comma-separated gap types to detect. Options:
            combination, scaling, contradiction, stale_direction.
            If None, all types are detected.

    Returns:
        Markdown-formatted list of detected gaps with type, description,
        evidence, and related nodes.
    """
    gap_det = get_gap_detector()

    parsed_types = None
    if gap_types:
        parsed_types = [t.strip() for t in gap_types.split(",") if t.strip()]

    gaps = gap_det.find_gaps(topic=topic, gap_types=parsed_types)

    if not gaps:
        return "No research gaps detected" + (f" for topic '{topic}'" if topic else "") + "."

    output = "# Research Gaps\n\n"
    if topic:
        output += f"**Topic:** {topic}\n\n"

    for i, gap in enumerate(gaps, 1):
        output += f"## Gap {i}: {gap.get('type', 'unknown')}\n\n"
        output += f"**Description:** {gap.get('description', 'N/A')}\n\n"
        if gap.get("evidence"):
            output += f"**Evidence:** {gap['evidence']}\n\n"
        if gap.get("related_nodes"):
            output += "**Related Nodes:**\n"
            for rn in gap["related_nodes"]:
                if isinstance(rn, dict):
                    output += f"- {rn.get('name', rn.get('id', 'unknown'))}\n"
                else:
                    output += f"- {rn}\n"
            output += "\n"

    return output


@mcp.tool()
def compare_methods(method_ids: str) -> str:
    """
    Compare multiple methods from the knowledge graph side by side.

    Args:
        method_ids: Comma-separated list of method node IDs to compare.

    Returns:
        Markdown-formatted comparison table showing each method's description,
        relationships (what it IMPROVES, USES, etc.), and connected results.
    """
    kg = get_kg_service()
    ids = [mid.strip() for mid in method_ids.split(",") if mid.strip()]

    if len(ids) < 2:
        return "Please provide at least 2 comma-separated method IDs to compare."

    methods_data = []
    for mid in ids:
        data = kg.get_node_with_relations(mid)
        if data:
            methods_data.append(data)

    if not methods_data:
        return "None of the provided method IDs were found."

    output = "# Method Comparison\n\n"

    for data in methods_data:
        node = data["node"]
        edges = data["edges"]
        neighbors = {n.id: n for n in data["neighbors"]}

        output += f"## {node.name}\n\n"
        output += f"**Description:** {node.description}\n\n"

        if node.aliases:
            output += f"**Aliases:** {', '.join(node.aliases)}\n\n"

        # Group edges by relation type
        edge_groups: dict[str, list[str]] = {}
        for edge in edges:
            if edge.source_node_id == node.id:
                target = neighbors.get(edge.target_node_id)
                target_name = target.name if target else edge.target_node_id
                edge_groups.setdefault(edge.relation_type, []).append(target_name)
            else:
                source = neighbors.get(edge.source_node_id)
                source_name = source.name if source else edge.source_node_id
                edge_groups.setdefault(f"(incoming) {edge.relation_type}", []).append(source_name)

        if edge_groups:
            output += "**Relationships:**\n"
            for rel_type, targets in edge_groups.items():
                output += f"- {rel_type}: {', '.join(targets)}\n"
            output += "\n"

        # Show connected results
        result_nodes = [n for n in data["neighbors"] if n.node_type == "result"]
        if result_nodes:
            output += "**Connected Results:**\n"
            for r in result_nodes:
                output += f"- {r.name}: {r.description[:100] if r.description else 'N/A'}\n"
            output += "\n"

        output += "---\n\n"

    return output


@mcp.tool()
def get_evidence(node_id: str) -> str:
    """
    Get source papers and related text chunks for a knowledge graph node.

    Args:
        node_id: The unique identifier of the knowledge graph node.

    Returns:
        Markdown-formatted list of source papers with their details and
        relevant text chunks that support this node.
    """
    db = get_db()
    node = db.get_kg_node(node_id)

    if not node:
        return f"Node `{node_id}` not found."

    output = f"# Evidence for: {node.name}\n\n"
    output += f"**Type:** {node.node_type}\n"
    output += f"**Description:** {node.description}\n\n"

    if not node.source_paper_ids:
        output += "_No source papers linked to this node._\n"
        return output

    output += "## Source Papers\n\n"
    for paper_id in node.source_paper_ids:
        paper = db.get_paper(paper_id)
        if paper:
            output += f"### {paper.title or paper_id}\n\n"
            if paper.authors:
                output += f"**Authors:** {', '.join(paper.authors[:5])}"
                if len(paper.authors) > 5:
                    output += f" _and {len(paper.authors) - 5} more_"
                output += "\n"
            if paper.published:
                output += f"**Published:** {paper.published}\n"
            if paper.abstract:
                output += f"\n**Abstract:** {paper.abstract[:300]}{'...' if paper.abstract and len(paper.abstract) > 300 else ''}\n"
            output += "\n"

            # Get chunks from this paper related to the node
            chunks = db.get_chunks_by_paper(paper_id)
            if chunks:
                relevant = []
                node_terms = [node.name.lower()] + [a.lower() for a in node.aliases]
                for chunk in chunks:
                    text_lower = chunk.text.lower() if chunk.text else ""
                    if any(term in text_lower for term in node_terms):
                        relevant.append(chunk)

                if relevant:
                    output += f"**Relevant Chunks ({len(relevant)}):**\n\n"
                    for chunk in relevant[:5]:
                        text_preview = chunk.text[:200] if chunk.text else "N/A"
                        output += f"> {text_preview}{'...' if chunk.text and len(chunk.text) > 200 else ''}\n\n"
        else:
            output += f"### Paper {paper_id}\n\n_Paper not found in database._\n\n"

    return output


# ======================================
# Agent Run Tools
# ======================================


@mcp.tool()
def start_agent_run(agent_id: str, directive: str, step_budget: int = 20,
                    token_budget: int = 100000, config: Optional[str] = None) -> str:
    """Start a new autonomous research agent run.

    Args:
        agent_id: ID of the agent to run
        directive: High-level research directive
        step_budget: Maximum loop iterations (default: 20)
        token_budget: Maximum tokens (default: 100000)
        config: Optional JSON config string (model, similarity_threshold, exploration_breadth, focus_areas)

    Returns:
        Run ID and status
    """
    from src.services.agent_service import AgentService
    db = get_db()
    service = AgentService(db)
    config_dict = json.loads(config) if config else None
    try:
        run = service.create_run(agent_id=agent_id, directive=directive,
                                 step_budget=step_budget, token_budget=token_budget,
                                 config=config_dict)
        return (f"Created agent run: {run['id']}\n"
                f"Status: {run['status']}\n"
                f"Agent: {agent_id}\n"
                f"Directive: {directive}\n"
                f"Budget: {step_budget} steps / {token_budget} tokens\n\n"
                f"Note: Run is in 'pending' state. Use the API POST /agents/runs to start with auto-execution, "
                f"or use the CLI with --wait flag.")
    except Exception as e:
        return f"Error creating agent run: {e}"


@mcp.tool()
def stop_agent_run(run_id: str) -> str:
    """Stop a running agent.

    Args:
        run_id: ID of the agent run to stop

    Returns:
        Final status and summary
    """
    from src.services.agent_service import AgentService
    db = get_db()
    service = AgentService(db)
    try:
        result = service.stop_run(run_id)
        if result:
            return (f"Stopped run: {result['id']}\n"
                    f"Status: {result['status']}\n"
                    f"Steps completed: {result['steps_taken']}/{result['step_budget']}\n"
                    f"Summary: {result.get('summary', 'N/A')}")
        return f"Run not found: {run_id}"
    except ValueError as e:
        return f"Error: {e}"


@mcp.tool()
def get_agent_run_status(run_id: str) -> str:
    """Get current status of an agent run.

    Args:
        run_id: ID of the agent run

    Returns:
        Run details with step log
    """
    from src.services.agent_service import AgentService
    db = get_db()
    service = AgentService(db)
    run = service.get_run(run_id)
    if not run:
        return f"Run not found: {run_id}"

    log = run.pop("log", [])
    output = (
        f"# Agent Run: {run['id']}\n\n"
        f"**Agent:** {run['agent_id']}\n"
        f"**Status:** {run['status']}\n"
        f"**Directive:** {run['directive']}\n"
        f"**Steps:** {run['steps_taken']}/{run['step_budget']}\n"
        f"**Tokens:** {run['tokens_used']}/{run['token_budget']}\n"
        f"**Items created:** {len(run.get('items_created', []))}\n"
        f"**Experiments:** {len(run.get('experiments_created', []))}\n"
    )
    if run.get("error_message"):
        output += f"**Error:** {run['error_message']}\n"
    if run.get("summary"):
        output += f"\n**Summary:** {run['summary']}\n"

    if log:
        output += "\n## Step Log\n\n"
        for entry in log:
            output += (f"- Step {entry['step_number']} [{entry['phase']}] "
                       f"{entry['action_type']}: {entry.get('output_summary', '')[:150]}\n")

    return output


@mcp.tool()
def list_agent_runs(agent_id: Optional[str] = None, status: Optional[str] = None,
                    limit: int = 20) -> str:
    """List agent runs.

    Args:
        agent_id: Optional filter by agent ID
        status: Optional filter by status (pending, running, completed, stopped, failed)
        limit: Maximum results (default: 20)

    Returns:
        Formatted list of runs
    """
    from src.services.agent_service import AgentService
    db = get_db()
    service = AgentService(db)
    runs, total = service.list_runs(agent_id=agent_id, status=status, limit=limit)

    if not runs:
        return "No agent runs found."

    output = [f"Agent Runs ({total} total):\n"]
    for r in runs:
        output.append(
            f"**{r['id']}** [{r['status']}]\n"
            f"- Agent: {r['agent_id']}\n"
            f"- Directive: {r['directive'][:80]}...\n"
            f"- Steps: {r['steps_taken']}/{r['step_budget']}\n"
            f"- Created: {r['created_at']}\n"
        )
    return "\n---\n".join(output)


# ═══════════════════════════════════════════════════════
# ORCHESTRATOR TOOLS
# ═══════════════════════════════════════════════════════

@mcp.tool()
def orchestrator_chat(message: str, session_id: Optional[str] = None) -> str:
    """Send a message to the research orchestrator and get a response.
    Creates a new session if session_id is not provided and no active session exists."""
    import asyncio
    db = get_db()
    from src.services.agent_service import AgentService
    from src.services.orchestrator_service import OrchestratorService
    from src.services.orchestrator_loop import OrchestratorLoop
    from src.services.research_service import ResearchService
    from src.services.experiment_service import ExperimentService
    from src.services.llm_provider import get_llm_provider

    agent_svc = AgentService(db)
    orch_svc = OrchestratorService(db, agent_svc)
    vs = get_vector_store()
    rs = ResearchService(db, vs)
    es = ExperimentService(db, rs)
    kg = KGService(db, vs, get_embedder())
    llm = get_llm_provider()

    if not session_id:
        session = orch_svc.get_or_create_active_session()
        session_id = session["id"]

    loop = OrchestratorLoop(db, orch_svc, agent_svc, rs, es, kg, llm)
    result = asyncio.get_event_loop().run_until_complete(loop.process_message(session_id, message))
    resp = result.get("orchestrator_response", {})
    return f"[Session: {session_id}]\n\n{resp.get('content', 'No response')}"


@mcp.tool()
def orchestrator_status(session_id: Optional[str] = None) -> str:
    """Get current orchestrator session status including agents."""
    db = get_db()
    from src.services.agent_service import AgentService
    from src.services.orchestrator_service import OrchestratorService

    agent_svc = AgentService(db)
    orch_svc = OrchestratorService(db, agent_svc)

    if not session_id:
        session = db.get_active_orchestrator_session()
        if not session:
            return "No active orchestrator session."
        session_id = session["id"]
    else:
        session = orch_svc.get_session(session_id)
        if not session:
            return f"Session not found: {session_id}"

    agents = orch_svc.get_session_agents(session_id)
    output = [
        f"**Session**: {session['id']}",
        f"**Status**: {session['status']}",
        f"**Goal**: {session.get('research_goal', 'Not set')}",
        f"**Budget**: {session['total_tokens_used']}/{session['global_token_budget']} tokens, "
        f"{session['total_steps_used']}/{session['global_step_budget']} steps",
        f"\n**Agents** ({len(agents)}):",
    ]
    for a in agents:
        output.append(
            f"- {a['id']} [{a['status']}] steps: {a['steps_taken']}/{a['step_budget']} | {a['directive'][:60]}"
        )
    return "\n".join(output)


@mcp.tool()
def orchestrator_pause_all(session_id: Optional[str] = None) -> str:
    """Pause all running agents in the active session."""
    db = get_db()
    from src.services.agent_service import AgentService
    from src.services.orchestrator_service import OrchestratorService

    agent_svc = AgentService(db)
    orch_svc = OrchestratorService(db, agent_svc)

    if not session_id:
        session = db.get_active_orchestrator_session()
        if not session:
            return "No active orchestrator session."
        session_id = session["id"]

    result = orch_svc.pause_all(session_id)
    return f"Paused {result['paused_count']} agents: {result['agent_run_ids']}"


@mcp.tool()
def orchestrator_resume_all(session_id: Optional[str] = None) -> str:
    """Resume all paused agents."""
    db = get_db()
    from src.services.agent_service import AgentService
    from src.services.orchestrator_service import OrchestratorService

    agent_svc = AgentService(db)
    orch_svc = OrchestratorService(db, agent_svc)

    if not session_id:
        session = db.get_active_orchestrator_session()
        if not session:
            return "No active orchestrator session."
        session_id = session["id"]

    result = orch_svc.resume_all(session_id)
    return f"Resumed {result['resumed_count']} agents. New IDs: {result['new_agent_run_ids']}"


@mcp.tool()
def orchestrator_stop_all(session_id: Optional[str] = None) -> str:
    """Stop all agents permanently."""
    db = get_db()
    from src.services.agent_service import AgentService
    from src.services.orchestrator_service import OrchestratorService

    agent_svc = AgentService(db)
    orch_svc = OrchestratorService(db, agent_svc)

    if not session_id:
        session = db.get_active_orchestrator_session()
        if not session:
            return "No active orchestrator session."
        session_id = session["id"]

    result = orch_svc.stop_all(session_id)
    return (f"Stopped {result['stopped_count']} agents. "
            f"Total tokens: {result['total_tokens_consumed']}, steps: {result['total_steps_taken']}")


# Entry point
def main():
    """Run the MCP server."""
    mcp.run()


if __name__ == "__main__":
    main()
