export interface ResearchSession {
  id: string
  status: string
  research_goal: string
  research_plan: string | null
  context_summary: string | null
  global_token_budget: number
  global_step_budget: number
  total_tokens_used: number
  total_steps_used: number
  created_at: string
  updated_at: string
}

export interface Citation {
  paper_id: string
  title: string
  arxiv_id: string
  excerpt: string
}

export interface ChatMessage {
  id: string
  session_id: string
  role: 'user' | 'orchestrator'
  content: string
  metadata: Record<string, unknown> | null
  citations?: Citation[]
  timestamp: string
}

export interface AgentTask {
  id: string
  agent_id?: string
  directive: string
  status: string
  step_budget?: number
  steps_taken: number
  tokens_used: number
  summary?: string | null
  error_message?: string | null
  created_at?: string
}

export type PipelineStatus = 'pending' | 'processing' | 'complete' | 'failed'

export interface Paper {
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

export interface PipelineStats {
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

export interface PipelineJob {
  id: string
  type: 'sync' | 'extract' | 'embed' | 'kg_extract' | 'cluster'
  status: 'running' | 'complete' | 'failed'
  progress: number
  total_items: number
  processed_items: number
  started_at: string
  completed_at: string | null
}

export interface LLMConfig {
  role: 'knowledge_graph' | 'agents' | 'orchestrator'
  model: string
  temperature: number
  max_tokens: number
  provider: string
  api_key_set: boolean
}

export interface AppConfig {
  llm_configs: LLMConfig[]
  embedding_model: string
  embedding_dimension: number
  arxiv_categories: string[]
  sync_interval_hours: number
  log_level: string
}
