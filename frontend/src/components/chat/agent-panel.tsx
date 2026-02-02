import { Bot } from 'lucide-react'
import { ScrollArea } from '@/components/ui/scroll-area'
import { Separator } from '@/components/ui/separator'
import { AgentCard } from './agent-card'
import type { AgentTask } from '@/types/api'

interface AgentPanelProps {
  agents: AgentTask[]
}

export function AgentPanel({ agents }: AgentPanelProps) {
  const running = agents.filter((a) => a.status === 'running')
  const pending = agents.filter((a) => a.status === 'pending')
  const completed = agents.filter((a) => a.status === 'completed' || a.status === 'failed' || a.status === 'stopped')

  return (
    <div className="flex h-full flex-col border-l border-border bg-background">
      <div className="flex items-center gap-2 border-b border-border px-4 py-3">
        <Bot className="h-4 w-4 text-muted-foreground" />
        <span className="text-xs font-medium text-muted-foreground uppercase tracking-wider">
          Agents ({agents.length})
        </span>
      </div>
      <ScrollArea className="flex-1">
        <div className="flex flex-col gap-2 p-3">
          {agents.length === 0 && (
            <p className="text-center text-xs text-muted-foreground py-8">
              No agents active. Send a message to start research.
            </p>
          )}
          {running.length > 0 && (
            <>
              <span className="text-[10px] font-medium text-muted-foreground uppercase tracking-wider px-1">
                Active
              </span>
              {running.map((a) => (
                <AgentCard key={a.id} agent={a} />
              ))}
            </>
          )}
          {pending.length > 0 && (
            <>
              <span className="text-[10px] font-medium text-muted-foreground uppercase tracking-wider px-1">
                Pending
              </span>
              {pending.map((a) => (
                <AgentCard key={a.id} agent={a} />
              ))}
            </>
          )}
          {completed.length > 0 && (
            <>
              {(running.length > 0 || pending.length > 0) && <Separator className="my-1" />}
              <span className="text-[10px] font-medium text-muted-foreground uppercase tracking-wider px-1">
                Completed
              </span>
              {completed.map((a) => (
                <AgentCard key={a.id} agent={a} />
              ))}
            </>
          )}
        </div>
      </ScrollArea>
    </div>
  )
}
