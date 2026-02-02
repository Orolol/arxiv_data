import { useState } from 'react'
import { usePipeline } from '@/hooks/use-pipeline'
import { PipelineOverview } from './pipeline-overview'
import { PaperHeatmap } from './paper-heatmap'
import { JobTracker } from './job-tracker/job-tracker'
import { PaperList } from './paper-list'

export function KBDashboard() {
  const { stats, isLoading } = usePipeline()
  const [syncDateRange, setSyncDateRange] = useState<{ from: string; to: string } | null>(null)

  const handleHeatmapCellClick = (_year: number, _week: number, weekStart: string, weekEnd: string) => {
    setSyncDateRange({ from: weekStart, to: weekEnd })
  }

  return (
    <div className="flex flex-col gap-6 p-6">
      <PipelineOverview stats={stats} isLoading={isLoading} />
      <PaperHeatmap onCellClick={handleHeatmapCellClick} />
      <JobTracker
        stats={stats}
        prefilledDateRange={syncDateRange}
        onDateRangeConsumed={() => setSyncDateRange(null)}
      />
      <div>
        <h3 className="mb-3 text-sm font-medium">Papers</h3>
        <PaperList />
      </div>
    </div>
  )
}
