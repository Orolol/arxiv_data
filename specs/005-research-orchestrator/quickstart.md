# Quickstart: Research Orchestrator

## Via Web UI

1. Navigate to `/ui/orchestrator`
2. Type your research goal: "Explore recent advances in Mixture-of-Experts architectures, focusing on routing mechanisms, scaling laws, and deployment challenges"
3. The orchestrator responds with a proposed plan breaking the topic into 3 sub-topics
4. Reply "looks good, start the agents" to confirm
5. Watch agents spawn in the side panel — each working on a different sub-topic
6. Ask "what's the status?" at any time to get a progress update
7. Say "pause all" to stop agents temporarily, "resume all" to continue
8. When agents complete, ask "synthesize findings" for a cross-cutting analysis

## Via CLI

```bash
# Start a new session
python -m src.cli.orchestrator chat send "Explore MoE architectures: routing, scaling, deployment"

# Check status
python -m src.cli.orchestrator status

# Send follow-up
python -m src.cli.orchestrator chat send "Start the agents with 10 steps each"

# View conversation
python -m src.cli.orchestrator chat history

# Fleet control
python -m src.cli.orchestrator pause-all
python -m src.cli.orchestrator resume-all
python -m src.cli.orchestrator stop-all

# List sessions
python -m src.cli.orchestrator sessions list
```

## Via API

```bash
# Create session
curl -X POST http://localhost:8000/orchestrator/sessions \
  -H "Content-Type: application/json" \
  -d '{"research_goal": "Explore MoE architectures", "global_token_budget": 200000}'

# Send chat message
curl -X POST http://localhost:8000/orchestrator/sessions/osess_abc123/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Start the agents"}'

# Check status
curl http://localhost:8000/orchestrator/sessions/osess_abc123

# Fleet control
curl -X POST http://localhost:8000/orchestrator/sessions/osess_abc123/pause-all
curl -X POST http://localhost:8000/orchestrator/sessions/osess_abc123/resume-all
curl -X POST http://localhost:8000/orchestrator/sessions/osess_abc123/stop-all

# Get conversation
curl http://localhost:8000/orchestrator/sessions/osess_abc123/chat?limit=20
```

## Expected Behavior

1. **Goal decomposition**: Orchestrator breaks "Explore MoE" into ~3 sub-topics (e.g., routing mechanisms, scaling laws, deployment)
2. **Agent spawning**: Each sub-topic gets its own agent run with allocated budgets
3. **Monitoring**: Orchestrator detects agent completions/failures and reports in chat
4. **Synthesis**: On request, orchestrator reads all agents' research items and produces a cross-cutting analysis
5. **Budget tracking**: Global token/step consumption visible at any time
