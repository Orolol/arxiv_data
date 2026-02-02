import { Progress } from '@/components/ui/progress'
import { Badge } from '@/components/ui/badge'
import { AlertTriangle } from 'lucide-react'
import { motion } from 'framer-motion'
import type { JobOperation } from '@/types/api'

const statusColors: Record<string, string> = {
  pending: 'bg-gray-500/20 text-gray-400',
  running: 'bg-blue-500/20 text-blue-400',
  completed: 'bg-green-500/20 text-green-400',
  failed: 'bg-red-500/20 text-red-400',
  stalled: 'bg-orange-500/20 text-orange-400',
}

function formatEta(seconds: number | null): string {
  if (seconds == null || seconds <= 0) return ''
  if (seconds < 60) return `~${Math.round(seconds)}s`
  if (seconds < 3600) return `~${Math.floor(seconds / 60)}m ${Math.round(seconds % 60)}s`
  const h = Math.floor(seconds / 3600)
  const m = Math.round((seconds % 3600) / 60)
  return `~${h}h ${m}m`
}

function formatThroughput(t: number | null): string {
  if (t == null) return ''
  return `${t.toFixed(1)}/s`
}

interface OperationProgressProps {
  operation: JobOperation
}

export function OperationProgress({ operation }: OperationProgressProps) {
  const { name, status, progress, total, processed, errors, error_message, throughput, eta_seconds } = operation

  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between text-xs">
        <div className="flex items-center gap-2">
          <span className="font-medium capitalize">{name.replace('_', ' ')}</span>
          <Badge variant="outline" className={`text-[10px] px-1.5 py-0 ${statusColors[status] ?? ''}`}>
            {status}
          </Badge>
          {status === 'stalled' && (
            <span className="flex items-center gap-1 text-orange-400">
              <AlertTriangle className="h-3 w-3" />
              <span>Stalled</span>
            </span>
          )}
        </div>
        <div className="flex items-center gap-3 text-muted-foreground">
          {status === 'running' && throughput != null && (
            <span>{formatThroughput(throughput)}</span>
          )}
          {status === 'running' && eta_seconds != null && (
            <span>{formatEta(eta_seconds)}</span>
          )}
          {status === 'running' && eta_seconds == null && processed < 10 && total > 0 && (
            <span className="text-muted-foreground/60">Calculating...</span>
          )}
          <span>{processed}/{total}</span>
          {errors > 0 && (
            <Badge variant="destructive" className="text-[10px] px-1.5 py-0">
              {errors} err
            </Badge>
          )}
        </div>
      </div>
      <motion.div
        initial={false}
        animate={{ opacity: 1 }}
        transition={{ duration: 0.3 }}
      >
        <Progress value={progress} className="h-1.5" />
      </motion.div>
      {error_message && status === 'failed' && (
        <p className="text-[10px] text-red-400 truncate" title={error_message}>
          {error_message}
        </p>
      )}
    </div>
  )
}
