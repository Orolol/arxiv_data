import { useState, useEffect, useCallback } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Play,
  RefreshCw,
  RotateCcw,
  Calendar,
  Cpu,
  Brain,
  Database,
  Loader2,
  CheckCircle2,
  XCircle,
  Minus,
  Plus,
} from 'lucide-react'
import { Card, CardContent } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Badge } from '@/components/ui/badge'
import { Separator } from '@/components/ui/separator'
import { api } from '@/lib/api'
import { SyncProgress } from './sync-progress'
import type { StatsResponse, SyncResponse, RetryResponse, PipelineStateResponse } from '@/types/api'

interface SyncPanelProps {
  stats: StatsResponse | undefined
  prefilledDateRange: { from: string; to: string } | null
  onDateRangeConsumed?: () => void
}

// --- Active Jobs Panel ---

function ActiveJobs() {
  const { data } = useQuery({
    queryKey: ['active-pipelines'],
    queryFn: () => api.get<{ pipelines: PipelineStateResponse[] }>('/pipeline/active'),
    refetchInterval: 2000,
  })

  const pipelines = data?.pipelines ?? []
  // Show running/pending first, then recent completed (last 5)
  const running = pipelines.filter((p) => p.status === 'running' || p.status === 'pending')
  const recent = pipelines
    .filter((p) => p.status === 'completed' || p.status === 'failed')
    .slice(-5)
    .reverse()

  const all = [...running, ...recent]

  if (all.length === 0) return null

  return (
    <div className="space-y-2">
      <div className="text-xs font-medium text-muted-foreground uppercase tracking-wider">
        Jobs ({running.length} active)
      </div>
      <div className="space-y-1.5">
        {all.map((p) => (
          <div
            key={p.pipeline_id}
            className="flex items-center gap-2 rounded-md bg-muted/50 px-3 py-2"
          >
            {(p.status === 'running' || p.status === 'pending') && (
              <Loader2 className="h-3.5 w-3.5 animate-spin text-blue-500 shrink-0" />
            )}
            {p.status === 'completed' && (
              <CheckCircle2 className="h-3.5 w-3.5 text-green-500 shrink-0" />
            )}
            {p.status === 'failed' && (
              <XCircle className="h-3.5 w-3.5 text-destructive shrink-0" />
            )}
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-1.5 text-xs">
                {p.operations.map((op) => (
                  <Badge
                    key={op.name}
                    variant="outline"
                    className="text-[10px] h-4 px-1 capitalize"
                  >
                    {op.name}
                    {op.total > 0 && (
                      <span className="ml-1 text-muted-foreground">
                        {op.processed}/{op.total}
                      </span>
                    )}
                  </Badge>
                ))}
              </div>
              {p.operations.some((op) => op.status === 'running') && (
                <div className="mt-1 h-1 w-full rounded-full bg-muted">
                  <div
                    className="h-1 rounded-full bg-blue-500 transition-all"
                    style={{
                      width: `${Math.round(
                        p.operations.reduce((a, o) => a + o.progress, 0) / p.operations.length
                      )}%`,
                    }}
                  />
                </div>
              )}
            </div>
            <span className="text-[10px] text-muted-foreground shrink-0">
              {p.pipeline_id.slice(0, 8)}
            </span>
          </div>
        ))}
      </div>
    </div>
  )
}

// --- Batch Size Selector ---

function BatchSizeSelector({
  value,
  onChange,
  disabled,
}: {
  value: number
  onChange: (v: number) => void
  disabled: boolean
}) {
  const presets = [100, 500, 1000, 5000]

  return (
    <div className="flex items-center gap-1.5">
      <span className="text-[10px] text-muted-foreground">Batch:</span>
      {presets.map((n) => (
        <button
          key={n}
          onClick={() => onChange(n)}
          disabled={disabled}
          className={`text-[10px] px-1.5 py-0.5 rounded border transition-colors ${
            value === n
              ? 'bg-primary text-primary-foreground border-primary'
              : 'border-border text-muted-foreground hover:border-foreground/30'
          } ${disabled ? 'opacity-50 cursor-not-allowed' : 'cursor-pointer'}`}
        >
          {n >= 1000 ? `${n / 1000}k` : n}
        </button>
      ))}
    </div>
  )
}

// --- Main Panel ---

export function SyncPanel({ stats, prefilledDateRange, onDateRangeConsumed }: SyncPanelProps) {
  const queryClient = useQueryClient()
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const [activePipelineId, setActivePipelineId] = useState<string | null>(null)
  const [isSyncing, setIsSyncing] = useState(false)
  const [batchSize, setBatchSize] = useState(500)

  // Pre-fill from heatmap click
  useEffect(() => {
    if (prefilledDateRange) {
      setDateFrom(prefilledDateRange.from)
      setDateTo(prefilledDateRange.to)
      onDateRangeConsumed?.()
    }
  }, [prefilledDateRange, onDateRangeConsumed])

  const handleSyncComplete = useCallback(() => {
    setIsSyncing(false)
    setActivePipelineId(null)
    queryClient.invalidateQueries({ queryKey: ['stats'] })
    queryClient.invalidateQueries({ queryKey: ['heatmap'] })
    queryClient.invalidateQueries({ queryKey: ['active-pipelines'] })
  }, [queryClient])

  const startJob = async (promise: Promise<SyncResponse | RetryResponse | { pipeline_id: string }>) => {
    try {
      setIsSyncing(true)
      const res = await promise
      setActivePipelineId((res as SyncResponse).pipeline_id)
      queryClient.invalidateQueries({ queryKey: ['active-pipelines'] })
    } catch {
      setIsSyncing(false)
    }
  }

  const handleCatchUp = () =>
    startJob(api.post<SyncResponse>('/sync/catch-up', {}))

  const handleDateRangeSync = () => {
    if (!dateFrom || !dateTo) return
    startJob(api.post<SyncResponse>('/sync/date-range', { date_from: dateFrom, date_to: dateTo }))
  }

  const handleProcessPending = (stage: string) =>
    startJob(api.post('/pipeline/process', { stage, limit: batchSize }))

  const handleRetryFailed = (stage: string) =>
    startJob(api.post<RetryResponse>('/pipeline/retry-failed', { stage }))

  const handleRefreshCounts = async () => {
    try {
      await api.post('/arxiv/refresh-counts?year_from=2020', {})
    } catch {
      // ignore
    }
  }

  const extractionPending = stats?.by_extraction_status?.pending ?? 0
  const embeddingPending = stats?.by_embedding_status?.pending ?? 0
  const kgPending = stats?.by_kg_status?.pending ?? 0

  const extractionFailed = stats?.by_extraction_status?.failed ?? 0
  const embeddingFailed = stats?.by_embedding_status?.failed ?? 0
  const kgFailed = stats?.by_kg_status?.failed ?? 0
  const totalFailed = extractionFailed + embeddingFailed + kgFailed

  return (
    <div>
      <h3 className="mb-3 text-sm font-medium">Sync & Processing</h3>
      <Card className="border-border/50">
        <CardContent className="p-4 space-y-4">
          {/* Active jobs */}
          <ActiveJobs />

          {/* Active sync progress */}
          {activePipelineId && (
            <SyncProgress pipelineId={activePipelineId} onComplete={handleSyncComplete} />
          )}

          {/* Process pending — the main feature */}
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-muted-foreground uppercase tracking-wider">
                Process Pending
              </span>
              <BatchSizeSelector value={batchSize} onChange={setBatchSize} disabled={isSyncing} />
            </div>
            <div className="grid grid-cols-3 gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => handleProcessPending('extract')}
                disabled={isSyncing || extractionPending === 0}
                className="gap-1.5 text-xs h-auto py-2 flex-col"
              >
                <Cpu className="h-4 w-4" />
                <span>Extract</span>
                <Badge variant="secondary" className="text-[10px] h-4 px-1">
                  {extractionPending.toLocaleString()} pending
                </Badge>
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={() => handleProcessPending('embed')}
                disabled={isSyncing || embeddingPending === 0}
                className="gap-1.5 text-xs h-auto py-2 flex-col"
              >
                <Brain className="h-4 w-4" />
                <span>Embed</span>
                <Badge variant="secondary" className="text-[10px] h-4 px-1">
                  {embeddingPending.toLocaleString()} pending
                </Badge>
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={() => handleProcessPending('kg_extract')}
                disabled={isSyncing || kgPending === 0}
                className="gap-1.5 text-xs h-auto py-2 flex-col"
              >
                <Database className="h-4 w-4" />
                <span>KG</span>
                <Badge variant="secondary" className="text-[10px] h-4 px-1">
                  {kgPending.toLocaleString()} pending
                </Badge>
              </Button>
            </div>
          </div>

          <Separator />

          {/* Catch up sync */}
          <div className="flex items-center gap-3">
            <Button
              variant="default"
              size="sm"
              onClick={handleCatchUp}
              disabled={isSyncing}
              className="gap-1.5"
            >
              <Play className="h-3.5 w-3.5" />
              Catch Up
            </Button>
            <span className="text-xs text-muted-foreground">
              Fetch papers since last sync
            </span>
          </div>

          {/* Date range sync */}
          <div className="space-y-2">
            <div className="flex items-center gap-2 text-xs text-muted-foreground">
              <Calendar className="h-3.5 w-3.5" />
              Sync by date range
            </div>
            <div className="flex items-center gap-2">
              <Input
                type="date"
                value={dateFrom}
                onChange={(e) => setDateFrom(e.target.value)}
                className="h-8 text-xs"
                disabled={isSyncing}
              />
              <span className="text-xs text-muted-foreground">to</span>
              <Input
                type="date"
                value={dateTo}
                onChange={(e) => setDateTo(e.target.value)}
                className="h-8 text-xs"
                disabled={isSyncing}
              />
              <Button
                variant="outline"
                size="sm"
                onClick={handleDateRangeSync}
                disabled={isSyncing || !dateFrom || !dateTo}
                className="gap-1.5 shrink-0"
              >
                <Play className="h-3.5 w-3.5" />
                Sync
              </Button>
            </div>
          </div>

          {/* Retry failed */}
          {totalFailed > 0 && (
            <>
              <Separator />
              <div className="space-y-2">
                <div className="flex items-center gap-2 text-xs text-muted-foreground">
                  <RotateCcw className="h-3.5 w-3.5" />
                  Retry failed papers
                </div>
                <div className="flex flex-wrap gap-2">
                  {extractionFailed > 0 && (
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => handleRetryFailed('extraction')}
                      disabled={isSyncing}
                      className="gap-1.5 text-xs"
                    >
                      <RotateCcw className="h-3 w-3" />
                      Extraction
                      <Badge variant="destructive" className="text-[10px] h-4 px-1">
                        {extractionFailed}
                      </Badge>
                    </Button>
                  )}
                  {embeddingFailed > 0 && (
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => handleRetryFailed('embedding')}
                      disabled={isSyncing}
                      className="gap-1.5 text-xs"
                    >
                      <RotateCcw className="h-3 w-3" />
                      Embedding
                      <Badge variant="destructive" className="text-[10px] h-4 px-1">
                        {embeddingFailed}
                      </Badge>
                    </Button>
                  )}
                  {kgFailed > 0 && (
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => handleRetryFailed('kg')}
                      disabled={isSyncing}
                      className="gap-1.5 text-xs"
                    >
                      <RotateCcw className="h-3 w-3" />
                      KG
                      <Badge variant="destructive" className="text-[10px] h-4 px-1">
                        {kgFailed}
                      </Badge>
                    </Button>
                  )}
                </div>
              </div>
            </>
          )}

          <Separator />

          {/* Refresh arXiv counts */}
          <div className="flex items-center gap-3">
            <Button
              variant="ghost"
              size="sm"
              onClick={handleRefreshCounts}
              className="gap-1.5 text-xs"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh arXiv Counts
            </Button>
            <span className="text-[10px] text-muted-foreground">
              Update heatmap coverage data via OAI-PMH
            </span>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}
