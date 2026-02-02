# Quickstart: Autonomous Research Agents

## Prerequisites
- Running arxiv_data system with populated KB
- LLM API key configured (`ARXIV_KB_LLM_API_KEY`)

## Start an Agent Run

### Via CLI
```bash
python -m src.cli.agents run \
  --agent-id "researcher-01" \
  --directive "Investigate recent advances in sparse attention and identify promising research directions" \
  --step-budget 15 \
  --wait
```

### Via API
```bash
curl -X POST http://localhost:8000/agents/runs \
  -H "Content-Type: application/json" \
  -d '{"agent_id": "researcher-01", "directive": "Investigate sparse attention", "step_budget": 15}'
```

### Via MCP
Use the `start_agent_run` tool with your MCP client.

## Monitor Progress
```bash
# Check status
python -m src.cli.agents status <run_id>

# List all runs
python -m src.cli.agents list --status running

# View results in research room
# Browse threads at http://localhost:8000/ui/research
```

## Stop an Agent
```bash
python -m src.cli.agents stop <run_id>
```

## What the Agent Does

Each iteration of the agent loop:
1. **Observe**: Searches KB, reads research room threads, explores knowledge graph
2. **Think**: Analyzes findings, identifies gaps, formulates ideas
3. **Act**: Posts research items (ideas, critiques, proposals), creates/runs experiments
4. **Evaluate**: Checks progress against directive, decides next step or stop

The agent posts all output to the research room as threaded items under its directive, so humans can follow along in real-time.
