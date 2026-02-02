import { useState } from 'react'
import { Card } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { ChevronDown, ChevronLeft, ChevronRight } from 'lucide-react'
import { AnimatePresence, motion } from 'framer-motion'
import { OperationProgress } from './operation-progress'
import { useJobHistory } from '@/hooks/use-jobs'
import type { Job, JobStatus } from '@/types/api'

const PAGE_SIZE = 10

const statusConfig: Record<string, { color: string; label: string }> = {
  completed: { color: 'bg-green-500/20 text-green-400 border-green-500/30', label: 'Completed' },
  failed: { color: 'bg-red-500/20 text-red-400 border-red-500/30', label: 'Failed' },
  cancelled: { color: 'bg-gray-500/20 text-gray-400 border-gray-500/30', label: 'Cancelled' },
}

function formatDuration(start: string | null, end: string | null): string {
  if (!start || !end) return '-'
  const ms = new Date(end).getTime() - new Date(start).getTime()
  const s = Math.floor(ms / 1000)
  if (s < 60) return `${s}s`
  if (s < 3600) return `${Math.floor(s / 60)}m ${s % 60}s`
  return `${Math.floor(s / 3600)}h ${Math.floor((s % 3600) / 60)}m`
}

function formatTimestamp(ts: string): string {
  return new Date(ts).toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function getJobStats(job: Job) {
  const processed = job.operations.reduce((sum, op) => sum + op.processed, 0)
  const errors = job.operations.reduce((sum, op) => sum + op.errors, 0)
  return { processed, errors }
}

type StatusFilter = 'all' | 'completed' | 'failed' | 'cancelled'

export function JobHistory() {
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('all')
  const [page, setPage] = useState(0)
  const [expandedId, setExpandedId] = useState<string | null>(null)

  const status = statusFilter === 'all' ? undefined : statusFilter as JobStatus
  const { jobs, total, isLoading } = useJobHistory({
    status,
    limit: PAGE_SIZE,
    offset: page * PAGE_SIZE,
  })

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE))

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <Select
          value={statusFilter}
          onValueChange={(v) => { setStatusFilter(v as StatusFilter); setPage(0) }}
        >
          <SelectTrigger className="w-40 h-8 text-xs">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All statuses</SelectItem>
            <SelectItem value="completed">Completed</SelectItem>
            <SelectItem value="failed">Failed</SelectItem>
            <SelectItem value="cancelled">Cancelled</SelectItem>
          </SelectContent>
        </Select>

        <span className="text-xs text-muted-foreground">
          {total} job{total !== 1 ? 's' : ''}
        </span>
      </div>

      {isLoading && jobs.length === 0 && (
        <p className="text-xs text-muted-foreground text-center py-8">Loading...</p>
      )}

      {!isLoading && jobs.length === 0 && (
        <p className="text-xs text-muted-foreground text-center py-8">No jobs found.</p>
      )}

      <div className="space-y-1.5">
        <AnimatePresence mode="popLayout">
          {jobs.map((job) => {
            const cfg = statusConfig[job.status] ?? statusConfig.completed
            const { processed, errors } = getJobStats(job)
            const isExpanded = expandedId === job.id

            return (
              <motion.div
                key={job.id}
                layout
                initial={{ opacity: 0, y: 5 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -5 }}
                transition={{ type: 'spring', stiffness: 250, damping: 25 }}
              >
                <Card
                  className="border border-border/50 cursor-pointer hover:border-border transition-colors"
                  onClick={() => setExpandedId(isExpanded ? null : job.id)}
                >
                  <div className="flex items-center gap-3 px-3 py-2">
                    <Badge variant="outline" className={`shrink-0 text-[10px] px-1.5 py-0 ${cfg.color}`}>
                      {cfg.label}
                    </Badge>
                    <span className="text-sm font-medium truncate flex-1">{job.name}</span>
                    <span className="text-xs text-muted-foreground tabular-nums">
                      {formatDuration(job.started_at, job.completed_at)}
                    </span>
                    <span className="text-xs text-muted-foreground tabular-nums">
                      {processed} items
                    </span>
                    {errors > 0 && (
                      <Badge variant="destructive" className="text-[10px] px-1.5 py-0">
                        {errors} err
                      </Badge>
                    )}
                    <span className="text-xs text-muted-foreground">
                      {formatTimestamp(job.completed_at ?? job.created_at)}
                    </span>
                    <ChevronDown
                      className={`h-3.5 w-3.5 text-muted-foreground transition-transform ${isExpanded ? 'rotate-180' : ''}`}
                    />
                  </div>

                  <AnimatePresence>
                    {isExpanded && job.operations.length > 0 && (
                      <motion.div
                        initial={{ height: 0, opacity: 0 }}
                        animate={{ height: 'auto', opacity: 1 }}
                        exit={{ height: 0, opacity: 0 }}
                        transition={{ duration: 0.2 }}
                        className="overflow-hidden"
                      >
                        <div className="px-3 pb-3 pt-1 space-y-2 border-t border-border/30">
                          {job.operations.map((op) => (
                            <OperationProgress key={op.id} operation={op} />
                          ))}
                          {job.error && (
                            <p className="text-xs text-red-400">{job.error}</p>
                          )}
                        </div>
                      </motion.div>
                    )}
                  </AnimatePresence>
                </Card>
              </motion.div>
            )
          })}
        </AnimatePresence>
      </div>

      {totalPages > 1 && (
        <div className="flex items-center justify-center gap-2">
          <Button
            size="icon"
            variant="ghost"
            className="h-7 w-7"
            disabled={page === 0}
            onClick={() => setPage((p) => p - 1)}
          >
            <ChevronLeft className="h-4 w-4" />
          </Button>
          <span className="text-xs text-muted-foreground tabular-nums">
            {page + 1} / {totalPages}
          </span>
          <Button
            size="icon"
            variant="ghost"
            className="h-7 w-7"
            disabled={page >= totalPages - 1}
            onClick={() => setPage((p) => p + 1)}
          >
            <ChevronRight className="h-4 w-4" />
          </Button>
        </div>
      )}
    </div>
  )
}
