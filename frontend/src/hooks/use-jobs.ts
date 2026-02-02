import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { Job, JobListResponse, JobStatus, CreateJobRequest } from '@/types/api'

interface JobHistoryFilters {
  status?: JobStatus
  limit?: number
  offset?: number
  since?: string
}

export function useJobHistory(filters: JobHistoryFilters = {}) {
  const params = new URLSearchParams()
  if (filters.status) params.set('status', filters.status)
  if (filters.limit != null) params.set('limit', String(filters.limit))
  if (filters.offset != null) params.set('offset', String(filters.offset))
  if (filters.since) params.set('since', filters.since)
  const qs = params.toString()

  const query = useQuery({
    queryKey: ['jobs-history', filters],
    queryFn: () => api.get<JobListResponse>(`/jobs${qs ? `?${qs}` : ''}`),
    refetchInterval: 10000,
  })

  return {
    jobs: query.data?.jobs ?? [],
    total: query.data?.total ?? 0,
    isLoading: query.isLoading,
    error: query.error,
  }
}

export function useJobs() {
  const query = useQuery({
    queryKey: ['jobs'],
    queryFn: () => api.get<JobListResponse>('/jobs'),
    refetchInterval: 2000,
  })

  return {
    jobs: query.data?.jobs ?? [],
    total: query.data?.total ?? 0,
    isLoading: query.isLoading,
    error: query.error,
    failureCount: query.failureCount,
  }
}

export function useJob(jobId: string | null) {
  const query = useQuery({
    queryKey: ['job', jobId],
    queryFn: () => api.get<Job>(`/jobs/${jobId}`),
    enabled: !!jobId,
    refetchInterval: (query) => {
      const status = query.state.data?.status
      if (!status) return 2000
      return ['completed', 'failed', 'cancelled'].includes(status) ? false : 2000
    },
  })

  return {
    job: query.data ?? null,
    isLoading: query.isLoading,
    error: query.error,
  }
}

export function useCreateJob() {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (request: CreateJobRequest) => api.post<Job>('/jobs', request),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['jobs'] })
    },
  })
}

export function usePauseJob() {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (jobId: string) => api.post<Job>(`/jobs/${jobId}/pause`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['jobs'] })
    },
  })
}

export function useResumeJob() {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (jobId: string) => api.post<Job>(`/jobs/${jobId}/resume`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['jobs'] })
    },
  })
}

export function useCancelJob() {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (jobId: string) => api.post<Job>(`/jobs/${jobId}/cancel`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['jobs'] })
    },
  })
}

export function useReorderQueue() {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (jobIds: string[]) => api.put<{ queue: Job[] }>('/jobs/queue/reorder', { job_ids: jobIds }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['jobs'] })
    },
  })
}
