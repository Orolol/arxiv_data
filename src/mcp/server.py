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


# Entry point
def main():
    """Run the MCP server."""
    mcp.run()


if __name__ == "__main__":
    main()
