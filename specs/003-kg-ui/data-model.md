# Data Model: Knowledge Graph UI

**Feature**: `003-kg-ui`
**Date**: 2026-02-01

## Existing Entities (read-only, from 002-knowledge-graph-pipeline)

This feature does not create new data entities. It renders existing KG entities in the browser. The data model documents what each UI view receives.

### Node List View

| Field | Source | Display |
|-------|--------|---------|
| id | KGNode.id | URL param for detail link |
| name | KGNode.name | Primary text |
| node_type | KGNode.node_type | Badge (concept, method, result, etc.) |
| description | KGNode.description | Truncated to 150 chars |
| source_paper_ids | KGNode.source_paper_ids | Count shown as "N papers" |
| cluster_id | KGNode.cluster_id | Link to cluster if set |

### Node Detail View

| Field | Source | Display |
|-------|--------|---------|
| (all node fields) | KGNode | Full display |
| aliases | KGNode.aliases | Comma-separated list |
| edges | KGEdge[] via get_edges_for_node | Table grouped by relation_type |
| neighbors | KGNode[] via get_node_with_relations | Linked node cards |
| source papers | Paper[] via source_paper_ids | Links to /ui/kb/paper/{id} |

### Edge Display (within node detail)

| Field | Source | Display |
|-------|--------|---------|
| relation_type | KGEdge.relation_type | Badge |
| direction | Computed (source vs target) | Arrow indicator |
| connected_node | KGNode (neighbor) | Link to /ui/kg/nodes/{id} |
| confidence | KGEdge.confidence | Percentage or bar |
| source_paper_id | KGEdge.source_paper_id | Link to paper |

### Cluster List View

| Field | Source | Display |
|-------|--------|---------|
| id | KGCluster.id | URL param |
| name | KGCluster.name | Primary text |
| summary | KGCluster.summary | Truncated to 200 chars |
| node_count | KGCluster.node_count | Stat number |
| paper_count | KGCluster.paper_count | Stat number |
| key_findings | KGCluster.key_findings | Count shown |

### Cluster Detail View

| Field | Source | Display |
|-------|--------|---------|
| (all cluster fields) | KGCluster | Full display |
| summary | KGCluster.summary | Full text block |
| key_findings | KGCluster.key_findings | Bulleted list |
| open_questions | KGCluster.open_questions | Bulleted list |
| member nodes | KGNode[] via get_kg_nodes_by_cluster | Table with type badges |
| subclusters | KGCluster[] via get_subclusters | Cards with links |

### Gap Results View

| Field | Source | Display |
|-------|--------|---------|
| type | gap dict "type" | Badge (combination, scaling, etc.) |
| description | gap dict "description" | Full text |
| evidence | gap dict "evidence" | Quoted text block |
| related_nodes | gap dict "related_nodes" | Links to node detail |

### Dashboard KG Stats

| Field | Source | Display |
|-------|--------|---------|
| total_nodes | db.get_kg_stats()["total_nodes"] | Stat number card |
| total_edges | db.get_kg_stats()["total_edges"] | Stat number card |
| total_clusters | db.get_kg_stats()["total_clusters"] | Stat number card |
| kg_extraction_pct | Computed from by_kg_status | Progress bar |

## No New Tables or Columns

This feature is purely a UI presentation layer. All data access uses existing Database, VectorStore, KGService, and GapDetector methods.
