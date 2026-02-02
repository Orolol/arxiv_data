import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Plus, MessageSquare } from 'lucide-react'
import { api } from '@/lib/api'
import { Button } from '@/components/ui/button'
import { ScrollArea } from '@/components/ui/scroll-area'
import { cn } from '@/lib/utils'
import type { ResearchSession } from '@/types/api'

interface SessionListProps {
  activeSessionId: string | null
  onSelect: (id: string) => void
}

export function SessionList({ activeSessionId, onSelect }: SessionListProps) {
  const queryClient = useQueryClient()

  const { data: sessions = [], isLoading } = useQuery({
    queryKey: ['sessions'],
    queryFn: async () => {
      const res = await api.get<{ sessions: ResearchSession[]; total: number }>('/orchestrator/sessions')
      return res.sessions
    },
  })

  const createSession = useMutation({
    mutationFn: (goal: string) =>
      api.post<ResearchSession>('/orchestrator/sessions', {
        research_goal: goal,
        global_step_budget: 30,
      }),
    onSuccess: (session) => {
      queryClient.invalidateQueries({ queryKey: ['sessions'] })
      onSelect(session.id)
    },
  })

  const handleNew = () => {
    const goal = prompt('Research goal:')
    if (goal?.trim()) {
      createSession.mutate(goal.trim())
    }
  }

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between border-b border-border p-3">
        <span className="text-xs font-medium text-muted-foreground uppercase tracking-wider">
          Sessions
        </span>
        <Button
          variant="ghost"
          size="icon"
          className="h-7 w-7"
          onClick={handleNew}
          disabled={createSession.isPending}
        >
          <Plus className="h-4 w-4" />
        </Button>
      </div>
      <ScrollArea className="flex-1">
        <div className="flex flex-col gap-0.5 p-1">
          {isLoading && (
            <div className="p-3 text-xs text-muted-foreground">Loading...</div>
          )}
          {sessions.map((s) => (
            <button
              key={s.id}
              onClick={() => onSelect(s.id)}
              className={cn(
                'flex items-start gap-2 rounded-md px-3 py-2 text-left text-sm transition-colors w-full',
                activeSessionId === s.id
                  ? 'bg-accent text-accent-foreground'
                  : 'hover:bg-accent/50 text-foreground/80',
              )}
            >
              <MessageSquare className="mt-0.5 h-3.5 w-3.5 shrink-0 text-muted-foreground" />
              <div className="min-w-0 flex-1">
                <div className="truncate font-medium text-xs">
                  {s.research_goal || 'Untitled session'}
                </div>
                <div className="text-xs text-muted-foreground">
                  {new Date(s.created_at).toLocaleDateString()}
                </div>
              </div>
            </button>
          ))}
          {!isLoading && sessions.length === 0 && (
            <div className="p-3 text-center text-xs text-muted-foreground">
              No sessions yet. Create one to start researching.
            </div>
          )}
        </div>
      </ScrollArea>
    </div>
  )
}
