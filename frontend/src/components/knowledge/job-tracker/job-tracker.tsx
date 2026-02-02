import { AnimatePresence } from 'framer-motion'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { useJobs } from '@/hooks/use-jobs'
import { JobCard } from './job-card'
import { JobActions } from './job-actions'
import { JobQueue } from './job-queue'
import { JobHistory } from './job-history'
import { ConnectionStatus } from './connection-status'
import type { StatsResponse } from '@/types/api'

interface JobTrackerProps {
  stats?: StatsResponse
  prefilledDateRange?: { from: string; to: string } | null
  onDateRangeConsumed?: () => void
}

export function JobTracker({ stats, prefilledDateRange, onDateRangeConsumed }: JobTrackerProps) {
  const { jobs, failureCount } = useJobs()

  const activeJobs = jobs.filter(j => ['running', 'paused', 'stalled'].includes(j.status))
  const queuedJobs = jobs.filter(j => j.status === 'queued')

  return (
    <div className="space-y-4">
      <ConnectionStatus failureCount={failureCount} />

      <Tabs defaultValue="active">
        <TabsList className="w-full">
          <TabsTrigger value="active" className="flex-1">
            Active
            {(activeJobs.length + queuedJobs.length) > 0 && (
              <span className="ml-1.5 text-xs text-muted-foreground">
                ({activeJobs.length + queuedJobs.length})
              </span>
            )}
          </TabsTrigger>
          <TabsTrigger value="history" className="flex-1">History</TabsTrigger>
        </TabsList>

        <TabsContent value="active" className="space-y-4 mt-4">
          <JobActions
            stats={stats}
            prefilledDateRange={prefilledDateRange}
            onDateRangeConsumed={onDateRangeConsumed}
          />

          {activeJobs.length > 0 && (
            <div className="space-y-2">
              <h3 className="text-xs font-medium text-muted-foreground uppercase tracking-wider">Active</h3>
              <AnimatePresence mode="popLayout">
                {activeJobs.map(job => (
                  <JobCard key={job.id} job={job} />
                ))}
              </AnimatePresence>
            </div>
          )}

          {queuedJobs.length > 0 && (
            <JobQueue jobs={queuedJobs} />
          )}
        </TabsContent>

        <TabsContent value="history" className="mt-4">
          <JobHistory />
        </TabsContent>
      </Tabs>
    </div>
  )
}
