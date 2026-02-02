import { useQuery } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { PipelineStats } from '@/types/api'

interface MetricsResponse {
  papers: PipelineStats
  active_jobs: Array<{
    id: string
    type: string
    status: string
    progress: number
    total_items: number
    processed_items: number
  }>
}

export function usePipeline() {
  const stats = useQuery({
    queryKey: ['stats'],
    queryFn: () => api.get<PipelineStats>('/stats'),
    refetchInterval: 2000,
  })

  const metrics = useQuery({
    queryKey: ['metrics'],
    queryFn: () => api.get<MetricsResponse>('/metrics'),
    refetchInterval: 2000,
  })

  return {
    stats: stats.data,
    metrics: metrics.data,
    isLoading: stats.isLoading || metrics.isLoading,
    error: stats.error || metrics.error,
  }
}
