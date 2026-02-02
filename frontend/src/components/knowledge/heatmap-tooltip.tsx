import type { HeatmapWeek } from '@/types/api'

interface HeatmapTooltipProps {
  week: HeatmapWeek
  x: number
  y: number
}

export function HeatmapTooltip({ week, x, y }: HeatmapTooltipProps) {
  const coverage =
    week.arxiv_count && week.arxiv_count > 0
      ? ((week.local_count / week.arxiv_count) * 100).toFixed(1)
      : null

  return (
    <div
      className="pointer-events-none absolute z-50 rounded-md border border-border bg-popover px-3 py-2 text-xs text-popover-foreground shadow-md"
      style={{ left: x + 12, top: y - 10 }}
    >
      <div className="font-medium">
        {week.week_start} — {week.week_end}
      </div>
      <div className="mt-1 space-y-0.5 text-muted-foreground">
        <div>
          <span className="font-medium text-foreground">{week.local_count}</span> papers in KB
        </div>
        {week.arxiv_count != null && (
          <div>
            <span className="font-medium text-foreground">{week.arxiv_count.toLocaleString()}</span>{' '}
            total on arXiv
          </div>
        )}
        {coverage && (
          <div>
            Coverage: <span className="font-medium text-foreground">{coverage}%</span>
          </div>
        )}
      </div>
    </div>
  )
}
