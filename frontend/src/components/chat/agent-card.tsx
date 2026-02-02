import { Bot, CheckCircle2, XCircle, Loader2, Clock } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent } from '@/components/ui/card'
import { cn } from '@/lib/utils'
import type { AgentTask } from '@/types/api'

interface AgentCardProps {
  agent: AgentTask
}

const statusConfig: Record<string, { icon: typeof Clock; color: string; bg: string; label: string }> = {
  pending: { icon: Clock, color: 'text-muted-foreground', bg: 'bg-muted', label: 'Pending' },
  running: { icon: Loader2, color: 'text-blue-500', bg: 'bg-blue-500/10', label: 'Running' },
  completed: { icon: CheckCircle2, color: 'text-green-500', bg: 'bg-green-500/10', label: 'Complete' },
  stopped: { icon: XCircle, color: 'text-orange-500', bg: 'bg-orange-500/10', label: 'Stopped' },
  failed: { icon: XCircle, color: 'text-destructive', bg: 'bg-destructive/10', label: 'Failed' },
}

const defaultConfig = { icon: Clock, color: 'text-muted-foreground', bg: 'bg-muted', label: 'Unknown' }

export function AgentCard({ agent }: AgentCardProps) {
  const config = statusConfig[agent.status] ?? defaultConfig
  const StatusIcon = config.icon
  const stepBudget = agent.step_budget ?? 0
  const progress =
    stepBudget > 0
      ? Math.round((agent.steps_taken / stepBudget) * 100)
      : 0

  return (
    <Card className="border-border/50">
      <CardContent className="p-3">
        <div className="flex items-start gap-2">
          <Bot className={cn('mt-0.5 h-4 w-4 shrink-0', config.color)} />
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2">
              <span className="truncate text-xs font-medium">{agent.directive}</span>
              <Badge variant="outline" className={cn('text-[10px] shrink-0', config.bg, config.color)}>
                <StatusIcon className={cn('mr-1 h-3 w-3', agent.status === 'running' && 'animate-spin')} />
                {config.label}
              </Badge>
            </div>
            <div className="mt-1.5 flex items-center gap-3 text-[10px] text-muted-foreground">
              <span>{agent.steps_taken}/{stepBudget} steps</span>
              <span>{agent.tokens_used} tokens</span>
            </div>
            {stepBudget > 0 && (
              <div className="mt-1.5 h-1 w-full rounded-full bg-muted">
                <div
                  className={cn('h-1 rounded-full transition-all', config.bg.replace('/10', ''))}
                  style={{ width: `${Math.min(progress, 100)}%` }}
                />
              </div>
            )}
            {agent.summary && (
              <p className="mt-1.5 text-xs text-muted-foreground line-clamp-2">
                {agent.summary}
              </p>
            )}
            {agent.error_message && (
              <p className="mt-1.5 text-xs text-destructive line-clamp-2">
                {agent.error_message}
              </p>
            )}
          </div>
        </div>
      </CardContent>
    </Card>
  )
}
