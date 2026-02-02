import { usePipeline } from '@/hooks/use-pipeline'
import { PipelineStatsView } from './pipeline-stats'
import { IngestionForm } from './ingestion-form'
import { PaperList } from './paper-list'

export function KBDashboard() {
  const { stats, isLoading } = usePipeline()

  return (
    <div className="flex flex-col gap-6 p-6">
      <PipelineStatsView stats={stats} isLoading={isLoading} />
      <IngestionForm />
      <div>
        <h3 className="mb-3 text-sm font-medium">Papers</h3>
        <PaperList />
      </div>
    </div>
  )
}
