# Quickstart: AI Research Workspace

## Prerequisites

- Python >= 3.10
- GPU with CUDA (for Docling extraction and embedding)
- ~40GB disk space (PDFs + markdown + databases)

## Setup

```bash
# Clone and install
cd arxiv_data
pip install -e .

# Copy environment config
cp .env.example .env
# Edit .env to set ARXIV_KB_* variables as needed
```

## Part 1: Knowledge Base

```bash
# Check current status
python -m src.cli stats

# Run full pipeline (sync → extract → embed)
python -m src.cli pipeline --days 7 --limit 100

# Search the knowledge base
python -m src.cli search "mixture of experts architectures"

# Start API server
python -m src.cli serve

# Start MCP server (for Claude integration)
python -m src.cli mcp
```

## Part 2: Research Room

```bash
# Start the API server (includes research room endpoints)
python -m src.cli serve

# Create a research item via API
curl -X POST http://localhost:8000/research/items \
  -H "Content-Type: application/json" \
  -d '{"agent_id": "agent-1", "item_type": "idea", "title": "Compare MoE routing strategies", "content": "...", "tags": ["moe", "routing"]}'

# Search research room
curl -X POST http://localhost:8000/research/search \
  -H "Content-Type: application/json" \
  -d '{"query": "mixture of experts routing"}'

# Create and manage experiments
curl -X POST http://localhost:8000/research/experiments \
  -H "Content-Type: application/json" \
  -d '{"agent_id": "agent-1", "proposal_item_id": "item-123", "hypothesis": "...", "methodology": "..."}'
```

## Part 3: Pilot UI

```bash
# Start server with UI
python -m src.cli serve

# Open browser to http://localhost:8000
# Dashboard shows: KB stats, pipeline status, research threads, experiments
```

## Observability

```bash
# Health check
curl http://localhost:8000/health

# Metrics
curl http://localhost:8000/metrics

# Activity log
curl "http://localhost:8000/activity?limit=20"
```
