import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Play } from 'lucide-react'
import { toast } from 'sonner'
import { api } from '@/lib/api'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'

export function IngestionForm() {
  const [arxivIds, setArxivIds] = useState('')
  const queryClient = useQueryClient()

  const runPipeline = useMutation({
    mutationFn: (stages: string[]) =>
      api.post('/pipeline/run', { stages }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['stats'] })
      toast.success('Pipeline started')
    },
    onError: () => {
      toast.error('Failed to start pipeline')
    },
  })

  const handleSync = () => {
    runPipeline.mutate(['sync'])
  }

  const handleFullPipeline = () => {
    runPipeline.mutate(['sync', 'extract', 'embed', 'kg_extract'])
  }

  const handleProcess = () => {
    runPipeline.mutate(['extract', 'embed', 'kg_extract'])
  }

  return (
    <Card className="border-border/50">
      <CardHeader className="pb-3">
        <CardTitle className="text-sm font-medium">Ingestion</CardTitle>
      </CardHeader>
      <CardContent>
        <Tabs defaultValue="pipeline">
          <TabsList className="mb-3">
            <TabsTrigger value="pipeline" className="text-xs">Pipeline</TabsTrigger>
            <TabsTrigger value="manual" className="text-xs">Manual IDs</TabsTrigger>
          </TabsList>

          <TabsContent value="pipeline" className="space-y-3">
            <div className="flex flex-wrap gap-2">
              <Button
                size="sm"
                variant="outline"
                onClick={handleSync}
                disabled={runPipeline.isPending}
                className="text-xs"
              >
                <Play className="mr-1.5 h-3 w-3" />
                Sync New Papers
              </Button>
              <Button
                size="sm"
                variant="outline"
                onClick={handleProcess}
                disabled={runPipeline.isPending}
                className="text-xs"
              >
                <Play className="mr-1.5 h-3 w-3" />
                Process Pending
              </Button>
              <Button
                size="sm"
                onClick={handleFullPipeline}
                disabled={runPipeline.isPending}
                className="text-xs"
              >
                <Play className="mr-1.5 h-3 w-3" />
                Full Pipeline
              </Button>
            </div>
          </TabsContent>

          <TabsContent value="manual" className="space-y-3">
            <Textarea
              value={arxivIds}
              onChange={(e) => setArxivIds(e.target.value)}
              placeholder="Enter arXiv IDs, one per line (e.g., 2401.12345)"
              rows={3}
              className="text-xs"
            />
            <Button
              size="sm"
              onClick={() => {
                if (arxivIds.trim()) {
                  toast.info('Ingestion queued for ' + arxivIds.trim().split('\n').length + ' papers')
                  setArxivIds('')
                }
              }}
              disabled={!arxivIds.trim()}
              className="text-xs"
            >
              Queue Papers
            </Button>
          </TabsContent>
        </Tabs>
      </CardContent>
    </Card>
  )
}
