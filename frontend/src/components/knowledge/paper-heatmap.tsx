import { useState, useCallback, useRef } from 'react'
import { Loader2 } from 'lucide-react'
import { Card, CardContent } from '@/components/ui/card'
import { useHeatmap } from '@/hooks/use-heatmap'
import { HeatmapTooltip } from './heatmap-tooltip'
import type { HeatmapWeek } from '@/types/api'

interface PaperHeatmapProps {
  onCellClick?: (year: number, week: number, weekStart: string, weekEnd: string) => void
}

const CELL_SIZE = 14
const CELL_GAP = 2
const LABEL_WIDTH = 48
const LEGEND_HEIGHT = 24

// 5-level green color scale (like GitHub)
const COLORS = [
  'var(--color-muted)',           // 0: empty
  'hsl(142, 40%, 80%)',           // 1: light
  'hsl(142, 50%, 60%)',           // 2: medium-light
  'hsl(142, 60%, 40%)',           // 3: medium
  'hsl(142, 70%, 30%)',           // 4: dark
]

function getColorLevel(count: number, maxCount: number): number {
  if (count === 0 || maxCount === 0) return 0
  const ratio = count / maxCount
  if (ratio <= 0.25) return 1
  if (ratio <= 0.5) return 2
  if (ratio <= 0.75) return 3
  return 4
}

export function PaperHeatmap({ onCellClick }: PaperHeatmapProps) {
  const { data, isLoading } = useHeatmap()
  const [tooltip, setTooltip] = useState<{ week: HeatmapWeek; x: number; y: number } | null>(null)
  const containerRef = useRef<HTMLDivElement>(null)

  const handleMouseEnter = useCallback(
    (week: HeatmapWeek, e: React.MouseEvent<SVGRectElement>) => {
      const containerRect = containerRef.current?.getBoundingClientRect()
      if (!containerRect) return
      setTooltip({
        week,
        x: e.clientX - containerRect.left,
        y: e.clientY - containerRect.top,
      })
    },
    [],
  )

  const handleMouseLeave = useCallback(() => {
    setTooltip(null)
  }, [])

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-8">
        <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" />
      </div>
    )
  }

  if (!data || data.weeks.length === 0) {
    return null
  }

  const { weeks, year_range, max_local_count } = data

  // Group weeks by year
  const weeksByYear = new Map<number, Map<number, HeatmapWeek>>()
  for (const w of weeks) {
    if (!weeksByYear.has(w.year)) weeksByYear.set(w.year, new Map())
    weeksByYear.get(w.year)!.set(w.week, w)
  }

  const totalWeeks = 53
  const svgWidth = LABEL_WIDTH + totalWeeks * (CELL_SIZE + CELL_GAP)
  const svgHeight = year_range.length * (CELL_SIZE + CELL_GAP) + LEGEND_HEIGHT

  return (
    <div>
      <h3 className="mb-3 text-sm font-medium">Paper Collection Timeline</h3>
      <Card className="border-border/50">
        <CardContent className="p-4 overflow-x-auto">
          <div ref={containerRef} className="relative">
            <svg
              width={svgWidth}
              height={svgHeight}
              className="block"
            >
              {year_range.map((year, yi) => (
                <g key={year}>
                  {/* Year label */}
                  <text
                    x={LABEL_WIDTH - 8}
                    y={yi * (CELL_SIZE + CELL_GAP) + CELL_SIZE - 2}
                    textAnchor="end"
                    className="fill-muted-foreground"
                    style={{ fontSize: 10 }}
                  >
                    {year}
                  </text>
                  {/* Week cells */}
                  {Array.from({ length: totalWeeks }, (_, wi) => {
                    const weekNum = wi + 1
                    const weekData = weeksByYear.get(year)?.get(weekNum)
                    const count = weekData?.local_count ?? 0
                    const level = getColorLevel(count, max_local_count)

                    // Create a synthetic HeatmapWeek for tooltip if no data
                    const syntheticWeek: HeatmapWeek = weekData ?? {
                      year,
                      week: weekNum,
                      local_count: 0,
                      arxiv_count: null,
                      week_start: '',
                      week_end: '',
                    }

                    return (
                      <rect
                        key={`${year}-${weekNum}`}
                        x={LABEL_WIDTH + wi * (CELL_SIZE + CELL_GAP)}
                        y={yi * (CELL_SIZE + CELL_GAP)}
                        width={CELL_SIZE}
                        height={CELL_SIZE}
                        rx={2}
                        fill={COLORS[level]}
                        className="cursor-pointer transition-opacity hover:opacity-80"
                        onMouseEnter={(e) => handleMouseEnter(syntheticWeek, e)}
                        onMouseLeave={handleMouseLeave}
                        onClick={() =>
                          onCellClick?.(
                            syntheticWeek.year,
                            syntheticWeek.week,
                            syntheticWeek.week_start,
                            syntheticWeek.week_end,
                          )
                        }
                      />
                    )
                  })}
                </g>
              ))}
              {/* Legend */}
              <g transform={`translate(${LABEL_WIDTH}, ${year_range.length * (CELL_SIZE + CELL_GAP) + 6})`}>
                <text x={0} y={10} className="fill-muted-foreground" style={{ fontSize: 10 }}>
                  Less
                </text>
                {COLORS.map((color, i) => (
                  <rect
                    key={i}
                    x={30 + i * (CELL_SIZE + CELL_GAP)}
                    y={0}
                    width={CELL_SIZE}
                    height={CELL_SIZE}
                    rx={2}
                    fill={color}
                  />
                ))}
                <text
                  x={30 + COLORS.length * (CELL_SIZE + CELL_GAP) + 4}
                  y={10}
                  className="fill-muted-foreground"
                  style={{ fontSize: 10 }}
                >
                  More
                </text>
              </g>
            </svg>
            {tooltip && <HeatmapTooltip week={tooltip.week} x={tooltip.x} y={tooltip.y} />}
          </div>
        </CardContent>
      </Card>
    </div>
  )
}
