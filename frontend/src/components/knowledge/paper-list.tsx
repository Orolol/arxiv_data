import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { api } from '@/lib/api'
import { ScrollArea } from '@/components/ui/scroll-area'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { PaperStatusRow } from './paper-status'
import type { Paper } from '@/types/api'

type Filter = 'all' | 'pending' | 'failed' | 'complete'

export function PaperList() {
  const [filter, setFilter] = useState<Filter>('all')

  const { data: papers = [], isLoading } = useQuery({
    queryKey: ['papers', filter],
    queryFn: () =>
      api.post<Paper[]>('/papers/filter', {
        status: filter === 'all' ? undefined : filter,
        limit: 100,
      }),
    refetchInterval: 5000,
  })

  return (
    <div className="flex flex-col">
      <Tabs value={filter} onValueChange={(v) => setFilter(v as Filter)}>
        <TabsList className="mb-3">
          <TabsTrigger value="all" className="text-xs">All</TabsTrigger>
          <TabsTrigger value="pending" className="text-xs">Pending</TabsTrigger>
          <TabsTrigger value="failed" className="text-xs">Failed</TabsTrigger>
          <TabsTrigger value="complete" className="text-xs">Complete</TabsTrigger>
        </TabsList>

        <TabsContent value={filter}>
          <ScrollArea className="h-[400px]">
            <div className="flex flex-col gap-1">
              {isLoading && (
                <div className="py-4 text-center text-xs text-muted-foreground">Loading papers...</div>
              )}
              {!isLoading && papers.length === 0 && (
                <div className="py-4 text-center text-xs text-muted-foreground">
                  No papers {filter !== 'all' ? `with status "${filter}"` : 'found'}.
                </div>
              )}
              {papers.map((paper) => (
                <PaperStatusRow key={paper.id} paper={paper} />
              ))}
            </div>
          </ScrollArea>
        </TabsContent>
      </Tabs>
    </div>
  )
}
