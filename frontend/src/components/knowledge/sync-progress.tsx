import { useEffect } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Loader2, CheckCircle2, XCircle } from 'lucide-react'
import { api } from '@/lib/api'
import { Card, CardContent } from '@/components/ui/card'
import type { PipelineStateResponse } from '@/types/api'

interface SyncProgressProps {
  pipelineId: string
  onComplete?: () => void
}

export function SyncProgress({ pipelineId, onComplete }: SyncProgressProps) {
  const queryClient = useQueryClient()

  const { data: state } = useQuery({
    queryKey: ['pipeline-status', pipelineId],
    queryFn: () => api.get<PipelineStateResponse>(`/pipeline/${pipelineId}/status`),
    refetchInterval: (query) => {
      const s = query.state.data?.status
      return s === 'completed' || s === 'failed' ? false : 2000
    },
  })

  useEffect(() => {
    if (state?.status === 'completed' || state?.status === 'failed') {
      // Invalidate stats/heatmap to refresh data
      queryClient.invalidateQueries({ queryKey: ['stats'] })
      queryClient.invalidateQueries({ queryKey: ['heatmap'] })
      onComplete?.()
    }
  }, [state?.status, queryClient, onComplete])

  if (!state) {
    return (
      <Card className="border-border/50">
        <CardContent className="flex items-center gap-2 p-3">
          <Loader2 className="h-4 w-4 animate-spin text-muted-foreground" />
          <span className="text-xs text-muted-foreground">Starting...</span>
        </CardContent>
      </Card>
    )
  }

  const isRunning = state.status === 'running' || state.status === 'pending'
  const isCompleted = state.status === 'completed'
  const isFailed = state.status === 'failed'

  return (
    <Card className="border-border/50">
      <CardContent className="p-3 space-y-2">
        <div className="flex items-center gap-2">
          {isRunning && <Loader2 className="h-4 w-4 animate-spin text-blue-500" />}
          {isCompleted && <CheckCircle2 className="h-4 w-4 text-green-500" />}
          {isFailed && <XCircle className="h-4 w-4 text-destructive" />}
          <span className="text-xs font-medium">
            {isRunning && 'Sync in progress...'}
            {isCompleted && 'Sync complete'}
            {isFailed && 'Sync failed'}
          </span>
        </div>
        {state.operations.map((op) => (
          <div key={op.name} className="space-y-1">
            <div className="flex items-center justify-between text-[10px] text-muted-foreground">
              <span className="capitalize">{op.name}</span>
              <span>
                {op.processed}/{op.total} {op.errors > 0 && `(${op.errors} errors)`}
              </span>
            </div>
            <div className="h-1 w-full rounded-full bg-muted">
              <div
                className={`h-1 rounded-full transition-all ${
                  op.status === 'failed' ? 'bg-destructive' : 'bg-blue-500'
                }`}
                style={{ width: `${op.progress}%` }}
              />
            </div>
            {op.error_message && (
              <p className="text-[10px] text-destructive">{op.error_message}</p>
            )}
          </div>
        ))}
      </CardContent>
    </Card>
  )
}
