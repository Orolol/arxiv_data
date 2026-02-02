# Data Model: Knowledge Graph Pipeline

**Feature**: `002-knowledge-graph-pipeline`
**Date**: 2026-01-31

## New Entities

### 1. KGNode (Knowledge Graph Node)

Represents a concept, method, result, limitation, future direction, dataset, or metric extracted from papers.

| Field | Type | Description |
|-------|------|-------------|
| id | string (PK) | Unique identifier (e.g., "node_abc123") |
| node_type | enum | concept, method, result, limitation, future_direction, dataset, metric |
| name | string | Canonical name (e.g., "Expert Choice Routing") |
| description | text | Full description of the node |
| aliases | JSON array | Alternative names (e.g., ["EC routing", "expert-choice"]) |
| source_paper_ids | JSON array | Papers that contributed to this node |
| properties | JSON object | Flexible properties (metrics, params, scale, etc.) |
| cluster_id | string (FK) | Reference to KGCluster |
| embedding_id | string | Reference to vector embedding |
| created_at | timestamp | |
| updated_at | timestamp | |

**Indexes**: node_type, cluster_id, FTS5 on (name, description)

**Uniqueness**: Enforced by deduplication logic (embedding similarity > 0.85 + alias matching + node_type guard), not by database constraint.

### 2. KGEdge (Knowledge Graph Edge)

A typed, directed relationship between two nodes.

| Field | Type | Description |
|-------|------|-------------|
| id | string (PK) | Unique identifier |
| source_node_id | string (FK) | Origin node |
| target_node_id | string (FK) | Target node |
| relation_type | enum | IMPROVES, EXTENDS, CONTRADICTS, COMPARES, USES, BUILDS_ON, MOTIVATED_BY, EVALUATED_ON, ACHIEVES |
| description | text | Human-readable description of the relationship |
| source_paper_id | string | Paper that asserts this relationship |
| confidence | float | 0.0-1.0, assigned by LLM extraction |
| evidence_chunk_ids | JSON array | Chunk IDs that support this edge |
| created_at | timestamp | |

**Indexes**: source_node_id, target_node_id, relation_type, source_paper_id

**Query default**: Edges with confidence ≥ 0.5 are returned by default; callers can override.

### 3. KGCluster (Knowledge Graph Cluster)

A group of semantically related nodes forming a research sub-domain.

| Field | Type | Description |
|-------|------|-------------|
| id | string (PK) | Unique identifier |
| name | string | Descriptive name (e.g., "MoE Routing Strategies") |
| description | text | Short description |
| parent_cluster_id | string (FK, nullable) | Parent cluster for 2-level hierarchy |
| node_count | integer | Number of nodes in this cluster |
| paper_count | integer | Number of unique papers across nodes |
| summary | text | LLM-generated summary |
| key_findings | JSON array | Top findings in the cluster |
| open_questions | JSON array | Identified open research questions |
| last_summary_node_count | integer | Node count at last summary generation (for 20% refresh threshold) |
| embedding_id | string | Reference to vector embedding |
| created_at | timestamp | |
| updated_at | timestamp | |

**Indexes**: parent_cluster_id

**Refresh rule**: Summary regenerated when node_count changes by ≥ 20% from last_summary_node_count.

### 4. PaperKnowledge (Extraction Output — transient)

Intermediate structured extraction from a single paper. Not persisted as-is — decomposed into nodes and edges.

| Field | Type | Description |
|-------|------|-------------|
| paper_id | string | Source paper |
| claims | list[Claim] | Main claims (text, confidence, evidence_type) |
| methods | list[Method] | Methods (name, description, aliases, builds_on) |
| results | list[Result] | Quantitative results (method, metric, value, dataset, baselines) |
| relations | list[Relation] | Inter-concept relations (source, target, type, description, confidence) |
| limitations | list[string] | Identified limitations |
| future_directions | list[string] | Suggested future work |

## Modified Entities

### papers (existing table)

| New Field | Type | Description |
|-----------|------|-------------|
| kg_status | string | "pending", "completed", "failed" — tracks KG extraction status |

## Vector Store Tables (LanceDB)

### kg_node_vectors

| Field | Type |
|-------|------|
| id | string |
| node_type | string |
| name | string |
| description | string |
| source_paper_ids | string (JSON) |
| cluster_id | string |
| vector | Vector(1024) |

### kg_cluster_vectors

| Field | Type |
|-------|------|
| id | string |
| name | string |
| summary | string |
| parent_cluster_id | string |
| vector | Vector(1024) |

## Relationships

```
KGNode *---1 KGCluster        (node belongs to cluster)
KGCluster *---1 KGCluster     (sub-cluster belongs to parent, 2-level max)
KGEdge *---1 KGNode           (source_node_id)
KGEdge *---1 KGNode           (target_node_id)
KGNode *---* Paper             (via source_paper_ids JSON array)
KGEdge *---1 Paper             (via source_paper_id)
KGEdge *---* EnrichedChunk     (via evidence_chunk_ids JSON array)
```

## State Transitions

### Paper KG Status
```
pending → completed    (KG extraction successful)
pending → failed       (LLM extraction failed)
failed → pending       (retry triggered)
failed → completed     (retry successful)
```

### Cluster Lifecycle
```
created → summarized   (LLM summary generated)
summarized → stale     (node_count changed ≥ 20% from last_summary_node_count)
stale → summarized     (summary regenerated)
```
