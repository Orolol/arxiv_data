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

// KB Sync Dashboard types

export interface StatsResponse {
  total_papers: number
  total_chunks: number
  total_enriched_chunks: number
  by_extraction_status: Record<string, number>
  by_embedding_status: Record<string, number>
  by_kg_status: Record<string, number>
  by_category: Record<string, number>
  completeness: {
    total_papers: number
    extracted_papers: number
    embedded_papers: number
    extraction_pct: number
    embedding_pct: number
  }
}

export interface HeatmapWeek {
  year: number
  week: number
  local_count: number
  arxiv_count: number | null
  week_start: string
  week_end: string
}

export interface HeatmapResponse {
  weeks: HeatmapWeek[]
  year_range: number[]
  max_local_count: number
  max_arxiv_count: number
}

export interface SyncResponse {
  pipeline_id: string
  status: string
  ws_url?: string
}

export interface RetryResponse {
  pipeline_id: string
  reset_count: number
  status: string
}

export interface ArxivCountsStatus {
  total_weeks_cached: number
  oldest_week: string | null
  newest_week: string | null
  last_refresh: string | null
}

export interface PipelineOperationState {
  name: string
  status: string
  progress: number
  total: number
  processed: number
  errors: number
  error_message: string | null
}

export interface PipelineStateResponse {
  pipeline_id: string
  status: string
  operations: PipelineOperationState[]
  started_at: string | null
  completed_at: string | null
  error: string | null
}

// Job Tracking types

export type JobStatus = 'queued' | 'running' | 'paused' | 'completed' | 'failed' | 'cancelled' | 'stalled'
export type OperationStatusType = 'pending' | 'running' | 'completed' | 'failed' | 'stalled'

export interface JobOperation {
  id: number
  job_id: string
  name: string
  status: OperationStatusType
  progress: number
  total: number
  processed: number
  errors: number
  error_message: string | null
  throughput: number | null
  eta_seconds: number | null
  started_at: string | null
  completed_at: string | null
  last_progress_at: string | null
}

export interface Job {
  id: string
  name: string
  status: JobStatus
  operations: JobOperation[]
  created_at: string
  started_at: string | null
  completed_at: string | null
  error: string | null
  queue_position: number | null
  config: Record<string, unknown>
}

export interface JobListResponse {
  jobs: Job[]
  total: number
}

export interface CreateJobRequest {
  name?: string
  operations: string[]
  config?: {
    batch_size?: number
    sync_days?: number
    date_from?: string
    date_to?: string
  }
}
