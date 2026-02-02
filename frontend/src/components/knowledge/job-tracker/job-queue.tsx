import { useState } from 'react'
import { Card } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { GripVertical, X } from 'lucide-react'
import { motion, AnimatePresence } from 'framer-motion'
import {
  DndContext,
  closestCenter,
  type DragEndEvent,
  KeyboardSensor,
  PointerSensor,
  useSensor,
  useSensors,
} from '@dnd-kit/core'
import {
  SortableContext,
  useSortable,
  verticalListSortingStrategy,
  arrayMove,
} from '@dnd-kit/sortable'
import { CSS } from '@dnd-kit/utilities'
import { useReorderQueue, useCancelJob } from '@/hooks/use-jobs'
import type { Job } from '@/types/api'

interface SortableQueueItemProps {
  job: Job
  onCancel: (id: string) => void
  isCancelling: boolean
}

function SortableQueueItem({ job, onCancel, isCancelling }: SortableQueueItemProps) {
  const {
    attributes,
    listeners,
    setNodeRef,
    transform,
    transition,
    isDragging,
  } = useSortable({ id: job.id })

  const style = {
    transform: CSS.Transform.toString(transform),
    transition,
  }

  const [confirmCancel, setConfirmCancel] = useState(false)

  return (
    <motion.div
      ref={setNodeRef}
      style={style}
      layout
      initial={{ opacity: 0, y: 5 }}
      animate={{ opacity: isDragging ? 0.5 : 1, y: 0 }}
      exit={{ opacity: 0, x: -20 }}
      transition={{ type: 'spring', stiffness: 250, damping: 25 }}
    >
      <Card className={`border border-border/50 ${isDragging ? 'shadow-lg z-10' : ''}`}>
        <div className="flex items-center gap-2 px-3 py-2">
          <button
            className="cursor-grab active:cursor-grabbing text-muted-foreground hover:text-foreground touch-none"
            {...attributes}
            {...listeners}
          >
            <GripVertical className="h-4 w-4" />
          </button>

          <span className="text-sm font-medium truncate flex-1">{job.name}</span>

          <div className="flex items-center gap-1.5">
            {job.operations.map((op) => (
              <Badge
                key={op.id}
                variant="outline"
                className="text-[10px] px-1.5 py-0 bg-gray-500/10 text-gray-400"
              >
                {op.name.replace('_', ' ')}
              </Badge>
            ))}
          </div>

          {confirmCancel ? (
            <div className="flex items-center gap-1 shrink-0">
              <Button
                size="sm"
                variant="destructive"
                className="h-6 text-xs"
                onClick={() => { onCancel(job.id); setConfirmCancel(false) }}
                disabled={isCancelling}
              >
                Confirm
              </Button>
              <Button
                size="sm"
                variant="ghost"
                className="h-6 text-xs"
                onClick={() => setConfirmCancel(false)}
              >
                No
              </Button>
            </div>
          ) : (
            <Button
              size="icon"
              variant="ghost"
              className="h-7 w-7 text-red-400 hover:text-red-300 shrink-0"
              onClick={() => setConfirmCancel(true)}
              disabled={isCancelling}
            >
              <X className="h-3.5 w-3.5" />
            </Button>
          )}
        </div>
      </Card>
    </motion.div>
  )
}

interface JobQueueProps {
  jobs: Job[]
}

export function JobQueue({ jobs }: JobQueueProps) {
  const reorderQueue = useReorderQueue()
  const cancelJob = useCancelJob()

  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 5 } }),
    useSensor(KeyboardSensor),
  )

  function handleDragEnd(event: DragEndEvent) {
    const { active, over } = event
    if (!over || active.id === over.id) return

    const oldIndex = jobs.findIndex((j) => j.id === active.id)
    const newIndex = jobs.findIndex((j) => j.id === over.id)
    if (oldIndex === -1 || newIndex === -1) return

    const reordered = arrayMove(jobs, oldIndex, newIndex)
    reorderQueue.mutate(reordered.map((j) => j.id))
  }

  return (
    <div className="space-y-2">
      <h3 className="text-xs font-medium text-muted-foreground uppercase tracking-wider">
        Queue ({jobs.length})
      </h3>
      <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={handleDragEnd}>
        <SortableContext items={jobs.map((j) => j.id)} strategy={verticalListSortingStrategy}>
          <AnimatePresence mode="popLayout">
            {jobs.map((job) => (
              <SortableQueueItem
                key={job.id}
                job={job}
                onCancel={(id) => cancelJob.mutate(id)}
                isCancelling={cancelJob.isPending}
              />
            ))}
          </AnimatePresence>
        </SortableContext>
      </DndContext>
    </div>
  )
}
