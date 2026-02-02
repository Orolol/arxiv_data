import { useQuery } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { HeatmapResponse } from '@/types/api'

export function useHeatmap(yearFrom?: number, yearTo?: number) {
  const params = new URLSearchParams()
  if (yearFrom) params.set('year_from', String(yearFrom))
  if (yearTo) params.set('year_to', String(yearTo))
  const qs = params.toString()

  const query = useQuery({
    queryKey: ['heatmap', yearFrom, yearTo],
    queryFn: () => api.get<HeatmapResponse>(`/stats/heatmap${qs ? `?${qs}` : ''}`),
    staleTime: 30000,
  })

  return {
    data: query.data,
    isLoading: query.isLoading,
    error: query.error,
    refetch: query.refetch,
  }
}
