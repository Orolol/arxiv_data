# Implementation Plan: Knowledge Graph UI

**Branch**: `003-kg-ui` | **Date**: 2026-02-01 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/003-kg-ui/spec.md`

## Summary

Add a Knowledge Graph UI section to the existing web interface. This is a read-only presentation layer over the fully-implemented KG backend (002-knowledge-graph-pipeline). Adds 5 new pages (node list, node detail, cluster list, cluster detail, gap finder), updates the dashboard with KG stats, and enriches paper detail with KG nodes. Uses the existing Jinja2 + HTMX + CSS design system.

## Technical Context

**Language/Version**: Python >=3.10
**Primary Dependencies**: FastAPI, Jinja2, HTMX (already in project)
**Storage**: SQLite + LanceDB (existing, read-only access from UI)
**Testing**: Manual validation + syntax checks (per project conventions)
**Target Platform**: Linux server, web browser
**Project Type**: Single project (server-rendered HTML with HTMX)
**Performance Goals**: All pages load <2s with up to 100K nodes
**Constraints**: Reuse existing CSS design system, no new JS dependencies
**Scale/Scope**: 5 new template pages, 1 modified template, 7 new route handlers, ~15 CSS rules

## Constitution Check

*GATE: Constitution is not customized (template placeholder). No gates to enforce. Proceeding.*

## Project Structure

### Documentation (this feature)

```text
specs/003-kg-ui/
├── plan.md              # This file
├── research.md          # Phase 0: no unknowns, documents decisions
├── data-model.md        # Phase 1: UI view models (existing backend entities)
└── tasks.md             # Phase 2 output (/speckit.tasks command)
```

### Source Code (repository root)

```text
src/
├── ui/
│   ├── routes.py                    # MODIFY: add KG route handlers + service accessors
│   ├── static/
│   │   └── styles.css               # MODIFY: add KG badge styles
│   └── templates/
│       ├── base.html                # MODIFY: add Knowledge Graph nav link
│       ├── dashboard.html           # MODIFY: add KG stats section
│       ├── partials/
│       │   └── dashboard_stats.html # MODIFY: add KG stats cards
│       ├── kb/
│       │   └── paper.html           # MODIFY: add KG nodes section
│       └── kg/                      # NEW: KG template directory
│           ├── nodes.html           # NEW: node list/search page
│           ├── node.html            # NEW: node detail page
│           ├── clusters.html        # NEW: cluster list page
│           ├── cluster.html         # NEW: cluster detail page
│           └── gaps.html            # NEW: gap finder page
├── storage/
│   └── database.py                  # MODIFY: fix get_all_kg_nodes to accept node_types filter
```

**Structure Decision**: Single project, extending existing `src/ui/` with a new `kg/` template subdirectory following the pattern established by `kb/`, `research/`, `experiments/`, and `pipeline/`.

## File Change Summary

### Modified Files (6)
| File | Change |
|------|--------|
| `src/ui/templates/base.html` | Add "Knowledge Graph" nav link with `nav_kg` block |
| `src/ui/routes.py` | Add 5 KG route handlers + `get_kg_service()` and `get_gap_detector()` accessors |
| `src/ui/static/styles.css` | Add badge styles for node types and relation types |
| `src/ui/templates/dashboard.html` | Add KG stats cards row |
| `src/ui/templates/partials/dashboard_stats.html` | Add KG stats (nodes, edges, clusters, extraction progress) |
| `src/ui/templates/kb/paper.html` | Add KG nodes section for processed papers |
| `src/storage/database.py` | Fix `get_all_kg_nodes` to accept `node_types` parameter |

### New Files (5)
| File | Purpose |
|------|---------|
| `src/ui/templates/kg/nodes.html` | Node list with search form + type filter + results table |
| `src/ui/templates/kg/node.html` | Node detail: metadata card, edges table, neighbor links |
| `src/ui/templates/kg/clusters.html` | Cluster list as cards with summary excerpts |
| `src/ui/templates/kg/cluster.html` | Cluster detail: summary, findings, questions, member nodes |
| `src/ui/templates/kg/gaps.html` | Gap finder: topic search form + categorized results |

## Route Design

| Route | Method | Handler | Template | Backend Call |
|-------|--------|---------|----------|-------------|
| `/ui/kg/nodes` | GET | `kg_nodes` | `kg/nodes.html` | `KGService.search_nodes()` or `db.get_all_kg_nodes()` |
| `/ui/kg/nodes/{node_id}` | GET | `kg_node_detail` | `kg/node.html` | `KGService.get_node_with_relations()` |
| `/ui/kg/clusters` | GET | `kg_clusters` | `kg/clusters.html` | `db.get_all_kg_clusters()` |
| `/ui/kg/clusters/{cluster_id}` | GET | `kg_cluster_detail` | `kg/cluster.html` | `db.get_kg_cluster()` + `db.get_kg_nodes_by_cluster()` + `db.get_subclusters()` |
| `/ui/kg/gaps` | GET | `kg_gaps` | `kg/gaps.html` | `GapDetector.find_gaps()` |

## CSS Badge Design

Node type badges (colored by semantic meaning):
- `.badge-concept` — blue (information)
- `.badge-method` — green (action)
- `.badge-result` — purple (outcome)
- `.badge-limitation` — amber (warning)
- `.badge-future_direction` — teal (forward)
- `.badge-dataset` — slate (data)
- `.badge-metric` — indigo (measurement)

Relation type badges (neutral, text-based):
- All relation types use `.badge-relation` with text content

Gap type badges:
- `.badge-combination` — blue
- `.badge-scaling` — amber
- `.badge-contradiction` — red
- `.badge-stale_direction` — gray

## Verification

1. `python -c "import ast; ast.parse(open('src/ui/routes.py').read())"` — syntax check
2. Start server: `python -m uvicorn src.api.main:app --host 0.0.0.0 --port 8000`
3. Test each page in browser:
   - `/ui/` — dashboard shows KG stats
   - `/ui/kg/nodes` — node list loads, search works, type filter works
   - `/ui/kg/nodes/{node_id}` — detail shows edges and neighbors
   - `/ui/kg/clusters` — cluster list with summaries
   - `/ui/kg/clusters/{cluster_id}` — detail with findings and member nodes
   - `/ui/kg/gaps` — gap finder with topic search
   - `/ui/kb/paper/{paper_id}` — KG nodes section on processed paper
