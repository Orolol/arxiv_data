import type { AgentTask, ChatMessage } from './api'

export type WSMessage =
  | { type: 'agent_spawned'; agent: AgentTask }
  | { type: 'agent_progress'; agent_id: string; step: string; papers: string[] }
  | { type: 'agent_complete'; agent_id: string; summary: string }
  | { type: 'agent_failed'; agent_id: string; error: string }
  | { type: 'orchestrator_chunk'; content: string }
  | { type: 'orchestrator_complete'; message: ChatMessage }
  | { type: 'orchestrator_thinking'; status: string }
  | { type: 'error'; message: string }
  | { type: 'connected'; session_id: string }
  | { type: 'pong' }
