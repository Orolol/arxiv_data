import { FileText, Cpu, Brain, Database, AlertCircle } from 'lucide-react'
import { Card, CardContent } from '@/components/ui/card'
import type { PipelineStats as PipelineStatsType } from '@/types/api'

interface PipelineStatsProps {
  stats: PipelineStatsType | undefined
  isLoading: boolean
}

const statCards = [
  {
    label: 'Total Papers',
    key: 'total_papers' as const,
    icon: FileText,
    color: 'text-foreground',
  },
  {
    label: 'Pending Extraction',
    key: 'pending_extraction' as const,
    icon: Cpu,
    color: 'text-orange-500',
  },
  {
    label: 'Pending Embedding',
    key: 'pending_embedding' as const,
    icon: Brain,
    color: 'text-blue-500',
  },
  {
    label: 'Pending KG',
    key: 'pending_kg' as const,
    icon: Database,
    color: 'text-purple-500',
  },
  {
    label: 'Complete',
    key: 'complete' as const,
    icon: FileText,
    color: 'text-green-500',
  },
  {
    label: 'Failed',
    key: 'failed' as const,
    icon: AlertCircle,
    color: 'text-destructive',
  },
]

export function PipelineStatsView({ stats, isLoading }: PipelineStatsProps) {
  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
      {statCards.map((card) => (
        <Card key={card.key} className="border-border/50">
          <CardContent className="p-4">
            <div className="flex items-center gap-2">
              <card.icon className={`h-4 w-4 ${card.color}`} />
              <span className="text-xs text-muted-foreground">{card.label}</span>
            </div>
            <div className="mt-2 text-2xl font-bold tabular-nums">
              {isLoading ? '—' : (stats?.[card.key] ?? 0)}
            </div>
          </CardContent>
        </Card>
      ))}
    </div>
  )
}
