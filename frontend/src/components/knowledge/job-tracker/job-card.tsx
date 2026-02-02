import { Card, CardContent, CardHeader } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Pause, Play, X, Clock, CheckCircle2, XCircle, Loader2, AlertTriangle, CircleDashed
} from 'lucide-react'
import { motion, AnimatePresence } from 'framer-motion'
import { OperationProgress } from './operation-progress'
import { usePauseJob, useResumeJob, useCancelJob } from '@/hooks/use-jobs'
import type { Job } from '@/types/api'
import { useState } from 'react'

const statusConfig: Record<string, { color: string; icon: React.ReactNode; label: string }> = {
  queued: { color: 'bg-gray-500/20 text-gray-300 border-gray-500/30', icon: <CircleDashed className="h-3.5 w-3.5" />, label: 'Queued' },
  running: { color: 'bg-blue-500/20 text-blue-400 border-blue-500/30', icon: <Loader2 className="h-3.5 w-3.5 animate-spin" />, label: 'Running' },
  paused: { color: 'bg-amber-500/20 text-amber-400 border-amber-500/30', icon: <Pause className="h-3.5 w-3.5" />, label: 'Paused' },
  completed: { color: 'bg-green-500/20 text-green-400 border-green-500/30', icon: <CheckCircle2 className="h-3.5 w-3.5" />, label: 'Completed' },
  failed: { color: 'bg-red-500/20 text-red-400 border-red-500/30', icon: <XCircle className="h-3.5 w-3.5" />, label: 'Failed' },
  cancelled: { color: 'bg-gray-500/20 text-gray-400 border-gray-500/30', icon: <X className="h-3.5 w-3.5" />, label: 'Cancelled' },
  stalled: { color: 'bg-orange-500/20 text-orange-400 border-orange-500/30', icon: <AlertTriangle className="h-3.5 w-3.5" />, label: 'Stalled' },
}

function formatElapsed(startedAt: string | null): string {
  if (!startedAt) return ''
  const ms = Date.now() - new Date(startedAt).getTime()
  const s = Math.floor(ms / 1000)
  if (s < 60) return `${s}s`
  if (s < 3600) return `${Math.floor(s / 60)}m ${s % 60}s`
  return `${Math.floor(s / 3600)}h ${Math.floor((s % 3600) / 60)}m`
}

function formatDuration(start: string | null, end: string | null): string {
  if (!start || !end) return ''
  const ms = new Date(end).getTime() - new Date(start).getTime()
  const s = Math.floor(ms / 1000)
  if (s < 60) return `${s}s`
  if (s < 3600) return `${Math.floor(s / 60)}m ${s % 60}s`
  return `${Math.floor(s / 3600)}h ${Math.floor((s % 3600) / 60)}m`
}

interface JobCardProps {
  job: Job
}

export function JobCard({ job }: JobCardProps) {
  const config = statusConfig[job.status] ?? statusConfig.queued
  const pauseJob = usePauseJob()
  const resumeJob = useResumeJob()
  const cancelJob = useCancelJob()
  const [showCancelConfirm, setShowCancelConfirm] = useState(false)

  const isActive = ['running', 'paused', 'stalled'].includes(job.status)
  const isPending = pauseJob.isPending || resumeJob.isPending || cancelJob.isPending

  return (
    <motion.div
      layout
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: -10 }}
      transition={{ type: 'spring', stiffness: 200, damping: 25 }}
    >
      <Card className={`border ${isActive ? 'border-' + job.status === 'running' ? 'blue' : 'amber' + '-500/30' : 'border-border/50'} transition-colors duration-300`}>
        <CardHeader className="py-3 px-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 min-w-0">
              <Badge variant="outline" className={`shrink-0 gap-1 ${config.color}`}>
                {config.icon}
                {config.label}
              </Badge>
              <span className="text-sm font-medium truncate">{job.name}</span>
            </div>
            <div className="flex items-center gap-1.5 shrink-0">
              {job.status === 'running' && (
                <>
                  <span className="text-xs text-muted-foreground flex items-center gap-1">
                    <Clock className="h-3 w-3" />
                    {formatElapsed(job.started_at)}
                  </span>
                  <Button
                    size="icon"
                    variant="ghost"
                    className="h-7 w-7 text-amber-400 hover:text-amber-300"
                    onClick={() => pauseJob.mutate(job.id)}
                    disabled={isPending}
                  >
                    <Pause className="h-3.5 w-3.5" />
                  </Button>
                </>
              )}
              {job.status === 'paused' && (
                <Button
                  size="icon"
                  variant="ghost"
                  className="h-7 w-7 text-green-400 hover:text-green-300"
                  onClick={() => resumeJob.mutate(job.id)}
                  disabled={isPending}
                >
                  <Play className="h-3.5 w-3.5" />
                </Button>
              )}
              {['completed', 'failed'].includes(job.status) && (
                <span className="text-xs text-muted-foreground">
                  {formatDuration(job.started_at, job.completed_at)}
                </span>
              )}
              {['running', 'paused', 'queued', 'stalled'].includes(job.status) && (
                <>
                  {showCancelConfirm ? (
                    <div className="flex items-center gap-1">
                      <Button size="sm" variant="destructive" className="h-6 text-xs" onClick={() => { cancelJob.mutate(job.id); setShowCancelConfirm(false) }} disabled={isPending}>
                        Confirm
                      </Button>
                      <Button size="sm" variant="ghost" className="h-6 text-xs" onClick={() => setShowCancelConfirm(false)}>
                        No
                      </Button>
                    </div>
                  ) : (
                    <Button
                      size="icon"
                      variant="ghost"
                      className="h-7 w-7 text-red-400 hover:text-red-300"
                      onClick={() => setShowCancelConfirm(true)}
                      disabled={isPending}
                    >
                      <X className="h-3.5 w-3.5" />
                    </Button>
                  )}
                </>
              )}
            </div>
          </div>
        </CardHeader>
        {job.operations.length > 0 && (
          <CardContent className="pt-0 pb-3 px-4 space-y-2">
            {job.operations.map((op) => (
              <OperationProgress key={op.id} operation={op} />
            ))}
          </CardContent>
        )}
        {job.error && (
          <CardContent className="pt-0 pb-3 px-4">
            <p className="text-xs text-red-400">{job.error}</p>
          </CardContent>
        )}
      </Card>
    </motion.div>
  )
}
