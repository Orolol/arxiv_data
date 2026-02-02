# Data Model: React Research UI

**Date**: 2026-02-02 | **Feature**: 006-react-research-ui

This document defines the TypeScript types used by the React frontend, derived from the existing backend API response schemas.

## Core Entities

### ResearchSession

```typescript
interface ResearchSession {
  id: string
  title: string
  goal: string
  status: "active" | "paused" | "completed" | "failed"
  created_at: string       // ISO datetime
  updated_at: string
  message_count: number
  agent_count: number
}
```

### ChatMessage

```typescript
interface ChatMessage {
  id: string
  session_id: string
  role: "user" | "orchestrator"
  content: string
  citations: Citation[]
  created_at: string
}

interface Citation {
  paper_id: string
  title: string
  arxiv_id: string
  excerpt: string          // Relevant passage from paper
}
```

### AgentTask

```typescript
interface AgentTask {
  id: string
  session_id: string
  sub_topic: string
  status: "pending" | "running" | "complete" | "failed"
  agent_type: string
  current_step: string     // Human-readable current action
  papers_consulted: string[]  // Paper IDs
  result_summary: string | null
  steps_completed: number
  steps_budget: number
  created_at: string
  updated_at: string
}
```

### Paper

```typescript
interface Paper {
  id: string
  arxiv_id: string
  title: string
  authors: string[]
  abstract: string
  categories: string[]
  published_date: string
  extraction_status: PipelineStatus
  embedding_status: PipelineStatus
  kg_status: PipelineStatus
  error_message: string | null
  error_stage: string | null
}

type PipelineStatus = "pending" | "processing" | "complete" | "failed"
```

### PipelineStats

```typescript
interface PipelineStats {
  total_papers: number
  pending_extraction: number
  pending_embedding: number
  pending_kg: number
  processing_extraction: number
  processing_embedding: number
  processing_kg: number
  complete: number
  failed: number
}
```

### PipelineJob

```typescript
interface PipelineJob {
  id: string
  type: "sync" | "extract" | "embed" | "kg_extract" | "cluster"
  status: "running" | "complete" | "failed"
  progress: number         // 0-100
  total_items: number
  processed_items: number
  started_at: string
  completed_at: string | null
}
```

### LLMConfig

```typescript
interface LLMConfig {
  role: "knowledge_graph" | "agents" | "orchestrator"
  model: string            // e.g., "gpt-4o", "claude-sonnet-4-20250514"
  temperature: number
  max_tokens: number
  provider: string         // e.g., "openai", "anthropic", "local"
  api_key_set: boolean     // Whether API key is configured (never expose actual key)
}
```

### AppConfig

```typescript
interface AppConfig {
  llm_configs: LLMConfig[]
  embedding_model: string
  embedding_dimension: number
  arxiv_categories: string[]
  sync_interval_hours: number
  log_level: string
}
```

## WebSocket Message Types

```typescript
type WSMessage =
  | { type: "agent_spawned"; agent: AgentTask }
  | { type: "agent_progress"; agent_id: string; step: string; papers: string[] }
  | { type: "agent_complete"; agent_id: string; summary: string }
  | { type: "agent_failed"; agent_id: string; error: string }
  | { type: "orchestrator_chunk"; content: string }
  | { type: "orchestrator_complete"; message: ChatMessage }
  | { type: "orchestrator_thinking"; status: string }
  | { type: "error"; message: string }
  | { type: "connected"; session_id: string }
```

## State Transitions

### Agent Lifecycle
```
pending → running → complete
                  → failed
```

### Session Lifecycle
```
active → paused → active
       → completed
       → failed
```

### Paper Pipeline (per stage)
```
pending → processing → complete
                     → failed → pending (retry)
```
