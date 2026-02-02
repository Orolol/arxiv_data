import { Badge } from '@/components/ui/badge'
import { cn } from '@/lib/utils'
import type { Paper, PipelineStatus } from '@/types/api'

interface PaperStatusProps {
  paper: Paper
}

const statusColors: Record<PipelineStatus, string> = {
  pending: 'bg-muted text-muted-foreground',
  processing: 'bg-blue-500/10 text-blue-500',
  complete: 'bg-green-500/10 text-green-500',
  failed: 'bg-destructive/10 text-destructive',
}

function StatusBadge({ label, status }: { label: string; status: PipelineStatus }) {
  return (
    <Badge variant="outline" className={cn('text-[10px]', statusColors[status])}>
      {label}: {status}
    </Badge>
  )
}

export function PaperStatusRow({ paper }: PaperStatusProps) {
  return (
    <div className="flex items-center gap-3 rounded-md border border-border/50 px-3 py-2">
      <div className="min-w-0 flex-1">
        <div className="truncate text-xs font-medium">{paper.title}</div>
        <div className="text-[10px] text-muted-foreground">{paper.arxiv_id}</div>
      </div>
      <div className="flex shrink-0 gap-1">
        <StatusBadge label="Ext" status={paper.extraction_status} />
        <StatusBadge label="Emb" status={paper.embedding_status} />
        <StatusBadge label="KG" status={paper.kg_status} />
      </div>
      {paper.error_message && (
        <span className="shrink-0 text-[10px] text-destructive max-w-[200px] truncate" title={paper.error_message}>
          {paper.error_stage}: {paper.error_message}
        </span>
      )}
    </div>
  )
}
