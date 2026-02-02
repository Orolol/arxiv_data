import { FileText, Cpu, Brain, Database, AlertTriangle, Loader2 } from 'lucide-react'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { cn } from '@/lib/utils'
import type { StatsResponse } from '@/types/api'

interface PipelineOverviewProps {
  stats: StatsResponse | undefined
  isLoading: boolean
}

interface StageData {
  label: string
  icon: typeof Cpu
  pending: number
  completed: number
  failed: number
  total: number
}

function StageCard({ stage }: { stage: StageData }) {
  const total = stage.total
  const completedPct = total > 0 ? Math.round((stage.completed / total) * 100) : 0

  return (
    <Card className="border-border/50">
      <CardContent className="p-4">
        <div className="flex items-center gap-2 mb-3">
          <stage.icon className="h-4 w-4 text-muted-foreground" />
          <span className="text-xs font-medium uppercase tracking-wider text-muted-foreground">
            {stage.label}
          </span>
        </div>
        <div className="space-y-2">
          <div className="flex items-baseline justify-between">
            <span className="text-2xl font-bold tabular-nums">{stage.completed}</span>
            <span className="text-xs text-muted-foreground">/ {total}</span>
          </div>
          {/* Progress bar */}
          <div className="h-1.5 w-full rounded-full bg-muted">
            <div
              className="h-1.5 rounded-full bg-green-500 transition-all"
              style={{ width: `${completedPct}%` }}
            />
          </div>
          {/* Status breakdown */}
          <div className="flex items-center gap-3 text-[10px] text-muted-foreground">
            <span className="flex items-center gap-1">
              <span className="inline-block h-1.5 w-1.5 rounded-full bg-muted-foreground" />
              {stage.pending} pending
            </span>
            <span className="flex items-center gap-1">
              <span className="inline-block h-1.5 w-1.5 rounded-full bg-green-500" />
              {stage.completed} done
            </span>
            {stage.failed > 0 && (
              <span className="flex items-center gap-1 text-destructive font-medium">
                <span className="inline-block h-1.5 w-1.5 rounded-full bg-destructive" />
                {stage.failed} failed
              </span>
            )}
          </div>
        </div>
      </CardContent>
    </Card>
  )
}

export function PipelineOverview({ stats, isLoading }: PipelineOverviewProps) {
  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-8">
        <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" />
      </div>
    )
  }

  if (!stats || stats.total_papers === 0) {
    return (
      <Card className="border-border/50">
        <CardContent className="flex flex-col items-center gap-2 py-8">
          <Database className="h-8 w-8 text-muted-foreground" />
          <p className="text-sm text-muted-foreground">
            Knowledge base is empty. Start by syncing papers from arXiv.
          </p>
        </CardContent>
      </Card>
    )
  }

  const stages: StageData[] = [
    {
      label: 'Total',
      icon: FileText,
      pending: 0,
      completed: stats.total_papers,
      failed: 0,
      total: stats.total_papers,
    },
    {
      label: 'Extraction',
      icon: Cpu,
      pending: stats.by_extraction_status?.pending ?? 0,
      completed: stats.by_extraction_status?.completed ?? 0,
      failed: stats.by_extraction_status?.failed ?? 0,
      total: stats.total_papers,
    },
    {
      label: 'Embedding',
      icon: Brain,
      pending: stats.by_embedding_status?.pending ?? 0,
      completed: stats.by_embedding_status?.completed ?? 0,
      failed: stats.by_embedding_status?.failed ?? 0,
      total: stats.total_papers,
    },
    {
      label: 'Knowledge Graph',
      icon: Database,
      pending: stats.by_kg_status?.pending ?? 0,
      completed: stats.by_kg_status?.completed ?? 0,
      failed: stats.by_kg_status?.failed ?? 0,
      total: stats.total_papers,
    },
  ]

  const totalFailed = stages.reduce((acc, s) => acc + s.failed, 0)

  return (
    <div>
      <div className="flex items-center gap-2 mb-3">
        <h3 className="text-sm font-medium">Pipeline Status</h3>
        {totalFailed > 0 && (
          <span className="flex items-center gap-1 text-xs text-destructive">
            <AlertTriangle className="h-3 w-3" />
            {totalFailed} failures
          </span>
        )}
      </div>
      <div className={cn('grid gap-3', 'grid-cols-2 lg:grid-cols-4')}>
        {stages.map((stage) => (
          <StageCard key={stage.label} stage={stage} />
        ))}
      </div>
    </div>
  )
}
