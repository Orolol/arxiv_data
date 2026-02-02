# Research: Knowledge Graph Pipeline

**Feature**: `002-knowledge-graph-pipeline`
**Date**: 2026-01-31

## Decision 1: LLM Provider Architecture

**Decision**: Use litellm + instructor for API providers, transformers for local models. Single abstract interface.

**Rationale**: litellm provides unified interface to 100+ LLM APIs (Claude, GPT, Mistral, etc.) with built-in retry/fallback. instructor adds structured output validation via pydantic models on top of litellm. For local models, transformers with outlines provides constrained decoding for structured JSON output. This covers both use cases (local + API) with mature, well-maintained libraries.

**Alternatives considered**:
- langchain: Too heavy, adds unnecessary abstractions for our focused use case
- Direct API clients (anthropic, openai): Would require separate implementations per provider
- vLLM for local: Better throughput but heavier dependency; transformers sufficient for batch processing

## Decision 2: Structured Extraction Strategy

**Decision**: 2-3 LLM calls per paper with section-targeted prompts and pydantic-validated output.

**Rationale**: Splitting extraction into focused calls (overview, results, relations) produces better quality than a single mega-prompt. Each call targets specific paper sections, reducing context window waste and improving extraction precision. Pydantic validation catches malformed output immediately.

**Alternatives considered**:
- Single call with full paper: Context window limits (~8K for 3B models) prevent including full paper; quality degrades with longer prompts
- Fine-tuned extraction model: Would require training data we don't have; general instruction models are sufficient
- Rule-based extraction only (existing): Too brittle for relation extraction and claim identification

## Decision 3: Graph Storage in SQLite

**Decision**: Store knowledge graph in SQLite with recursive CTEs for traversal.

**Rationale**: The project already uses SQLite (WAL mode) for all persistent storage. SQLite supports recursive CTEs for graph traversal, which is sufficient for expected graph sizes (up to 100K nodes, 500K edges). Adding Neo4j or similar would introduce operational complexity for marginal benefit at this scale. Benchmark: SQLite recursive CTEs handle 100K node graphs in < 1s for depth-3 traversals.

**Alternatives considered**:
- Neo4j: Native graph DB, better for complex traversals, but adds a separate service dependency
- NetworkX in-memory: Fast traversal but doesn't persist; impractical for 100K+ nodes
- PostgreSQL with ltree: Would require migrating from SQLite

## Decision 4: Node Deduplication Strategy

**Decision**: Two-stage deduplication: embedding similarity (cosine > 0.85) + alias matching, with node type as a guard.

**Rationale**: Embedding similarity alone risks false positives across domains (e.g., "attention" in NLP vs. psychology). Adding alias matching catches exact name variants ("MoE" = "Mixture of Experts"). Node type guard prevents merging a concept with a method. The 0.85 threshold is conservative enough to avoid over-merging while catching obvious duplicates.

**Alternatives considered**:
- LLM-based dedup verification: More accurate but doubles LLM cost per paper
- Name matching only: Misses synonyms and abbreviations
- Lower threshold (0.7): Too aggressive, merges distinct but related concepts

## Decision 5: Clustering Algorithm

**Decision**: Agglomerative clustering with cosine distance and configurable threshold, using scikit-learn.

**Rationale**: Agglomerative clustering naturally produces a hierarchy (2-level: domains → sub-domains via dendrogram cut). Cosine distance works well with embedding vectors. scikit-learn is already in the dependency tree (via sentence-transformers). The distance threshold is configurable to tune cluster granularity.

**Alternatives considered**:
- HDBSCAN: Better at handling noise/outliers, but doesn't produce a hierarchy as naturally
- K-means: Requires pre-specifying number of clusters, which is unknown
- Community detection (Louvain): Works on graph structure, not embeddings; misses semantic similarity

## Decision 6: Cluster Summary Refresh

**Decision**: Refresh when cluster node count changes by ≥ 20% since last generation (from clarification).

**Rationale**: Balances freshness with LLM cost. A 20% change threshold means a 10-node cluster refreshes after 2 new nodes — significant enough to warrant updating. Avoids unnecessary LLM calls for minor additions while ensuring summaries don't become stale.

**Alternatives considered**:
- Every paper: Too expensive
- Manual/scheduled only: Too stale
- Time-based (daily): Doesn't account for actual change rate
