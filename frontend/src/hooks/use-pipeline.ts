import { useQuery } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { StatsResponse } from '@/types/api'

export function usePipeline() {
  const stats = useQuery({
    queryKey: ['stats'],
    queryFn: () => api.get<StatsResponse>('/stats'),
    refetchInterval: 3000,
  })

  return {
    stats: stats.data,
    isLoading: stats.isLoading,
    error: stats.error,
  }
}
