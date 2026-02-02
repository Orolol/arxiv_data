# WebSocket Protocol: Orchestrator Chat

**Date**: 2026-02-02 | **Feature**: 006-react-research-ui

## Connection

```
ws://{host}:{port}/ws/orchestrator/{session_id}
```

Connects to an active orchestrator session. The connection persists for the session lifetime.

## Client → Server Messages

### Send Chat Message
```json
{
  "type": "user_message",
  "content": "What are the latest advances in transformer efficiency?"
}
```

### Control Commands
```json
{ "type": "pause_all" }
{ "type": "resume_all" }
{ "type": "stop_all" }
{ "type": "synthesize" }
```

## Server → Client Messages

### Connection Established
```json
{
  "type": "connected",
  "session_id": "abc-123"
}
```

### Orchestrator Thinking
```json
{
  "type": "orchestrator_thinking",
  "status": "Analyzing question and planning research strategy..."
}
```

### Orchestrator Response Streaming
```json
{
  "type": "orchestrator_chunk",
  "content": "Based on recent research, "
}
```

### Orchestrator Response Complete
```json
{
  "type": "orchestrator_complete",
  "message": {
    "id": "msg-456",
    "session_id": "abc-123",
    "role": "orchestrator",
    "content": "Based on recent research, there are three main approaches...",
    "citations": [
      {
        "paper_id": "paper-789",
        "title": "FlashAttention-3: Fast and Exact Attention",
        "arxiv_id": "2407.08691",
        "excerpt": "We propose FlashAttention-3 which leverages..."
      }
    ],
    "created_at": "2026-02-02T14:30:00Z"
  }
}
```

### Agent Spawned
```json
{
  "type": "agent_spawned",
  "agent": {
    "id": "agent-001",
    "session_id": "abc-123",
    "sub_topic": "Attention mechanism optimization",
    "status": "pending",
    "agent_type": "researcher",
    "current_step": "Initializing...",
    "papers_consulted": [],
    "result_summary": null,
    "steps_completed": 0,
    "steps_budget": 10,
    "created_at": "2026-02-02T14:30:01Z",
    "updated_at": "2026-02-02T14:30:01Z"
  }
}
```

### Agent Progress
```json
{
  "type": "agent_progress",
  "agent_id": "agent-001",
  "step": "Searching knowledge base for attention mechanisms...",
  "papers": ["paper-789", "paper-012"]
}
```

### Agent Complete
```json
{
  "type": "agent_complete",
  "agent_id": "agent-001",
  "summary": "Found 12 papers on attention optimization. Key approaches: FlashAttention variants, linear attention, sparse attention..."
}
```

### Agent Failed
```json
{
  "type": "agent_failed",
  "agent_id": "agent-001",
  "error": "Step budget exhausted without conclusive findings"
}
```

### Error
```json
{
  "type": "error",
  "message": "Session not found or expired"
}
```

## Reconnection Protocol

1. Client detects disconnection (WebSocket `close` event)
2. Wait with exponential backoff: 1s, 2s, 4s, 8s, max 30s
3. Reconnect to same session URL
4. On `connected` message, fetch full chat history via REST `GET /orchestrator/sessions/{id}/chat` to catch missed messages
5. Resume normal WebSocket operation

## Heartbeat

- Client sends `{ "type": "ping" }` every 30s
- Server responds `{ "type": "pong" }`
- If no pong received within 10s, client triggers reconnection
