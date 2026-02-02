import { useState } from 'react'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Play, Settings2 } from 'lucide-react'
import { useCreateJob } from '@/hooks/use-jobs'
import type { StatsResponse, CreateJobRequest } from '@/types/api'

const OPERATIONS = [
  { id: 'sync', label: 'Sync' },
  { id: 'extract', label: 'Extract' },
  { id: 'embed', label: 'Embed' },
  { id: 'kg_extract', label: 'KG Extract' },
] as const

const BATCH_SIZES = [100, 500, 1000, 5000] as const

interface JobActionsProps {
  stats?: StatsResponse
  prefilledDateRange?: { from: string; to: string } | null
  onDateRangeConsumed?: () => void
}

export function JobActions({ stats, prefilledDateRange, onDateRangeConsumed }: JobActionsProps) {
  const [selectedOps, setSelectedOps] = useState<string[]>(['extract'])
  const [batchSize, setBatchSize] = useState(500)
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const [showConfig, setShowConfig] = useState(false)
  const createJob = useCreateJob()

  // Apply prefilled date range
  if (prefilledDateRange && dateFrom !== prefilledDateRange.from) {
    setDateFrom(prefilledDateRange.from)
    setDateTo(prefilledDateRange.to)
    if (!selectedOps.includes('sync')) {
      setSelectedOps(prev => ['sync', ...prev])
    }
    onDateRangeConsumed?.()
  }

  const toggleOp = (op: string) => {
    setSelectedOps(prev =>
      prev.includes(op) ? prev.filter(o => o !== op) : [...prev, op]
    )
  }

  const handleStart = () => {
    if (selectedOps.length === 0) return

    const config: Record<string, unknown> = {
      batch_size: batchSize,
      operations: selectedOps,
    }
    if (selectedOps.includes('sync') && dateFrom && dateTo) {
      config.date_from = dateFrom
      config.date_to = dateTo
    }

    const opLabels = selectedOps.map(o => o.replace('_', ' ')).join(', ')
    const name = `${opLabels} (batch ${batchSize})`

    createJob.mutate({
      name,
      operations: selectedOps,
      config: config as CreateJobRequest['config'],
    })
  }

  const pendingExtraction = stats?.by_extraction_status?.pending ?? 0
  const pendingEmbedding = stats?.by_embedding_status?.pending ?? 0

  return (
    <Card>
      <CardHeader className="py-3 px-4">
        <div className="flex items-center justify-between">
          <CardTitle className="text-sm font-medium">New Job</CardTitle>
          <Button
            size="icon"
            variant="ghost"
            className="h-7 w-7"
            onClick={() => setShowConfig(!showConfig)}
          >
            <Settings2 className="h-3.5 w-3.5" />
          </Button>
        </div>
      </CardHeader>
      <CardContent className="pt-0 pb-3 px-4 space-y-3">
        <div className="flex flex-wrap gap-2">
          {OPERATIONS.map(op => (
            <label key={op.id} className="flex items-center gap-1.5 text-xs cursor-pointer">
              <Checkbox
                checked={selectedOps.includes(op.id)}
                onCheckedChange={() => toggleOp(op.id)}
              />
              <span>{op.label}</span>
              {op.id === 'extract' && pendingExtraction > 0 && (
                <span className="text-muted-foreground">({pendingExtraction})</span>
              )}
              {op.id === 'embed' && pendingEmbedding > 0 && (
                <span className="text-muted-foreground">({pendingEmbedding})</span>
              )}
            </label>
          ))}
        </div>

        {showConfig && (
          <div className="space-y-2 pt-1">
            <div>
              <Label className="text-xs text-muted-foreground">Batch size</Label>
              <div className="flex gap-1 mt-1">
                {BATCH_SIZES.map(size => (
                  <Button
                    key={size}
                    size="sm"
                    variant={batchSize === size ? 'default' : 'outline'}
                    className="h-6 text-xs px-2"
                    onClick={() => setBatchSize(size)}
                  >
                    {size}
                  </Button>
                ))}
              </div>
            </div>
            {selectedOps.includes('sync') && (
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <Label className="text-xs text-muted-foreground">From</Label>
                  <Input
                    type="date"
                    value={dateFrom}
                    onChange={e => setDateFrom(e.target.value)}
                    className="h-7 text-xs"
                  />
                </div>
                <div>
                  <Label className="text-xs text-muted-foreground">To</Label>
                  <Input
                    type="date"
                    value={dateTo}
                    onChange={e => setDateTo(e.target.value)}
                    className="h-7 text-xs"
                  />
                </div>
              </div>
            )}
          </div>
        )}

        <Button
          size="sm"
          className="w-full h-8"
          onClick={handleStart}
          disabled={selectedOps.length === 0 || createJob.isPending}
        >
          <Play className="h-3.5 w-3.5 mr-1.5" />
          {createJob.isPending ? 'Starting...' : 'Start Job'}
        </Button>
      </CardContent>
    </Card>
  )
}
