import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { AlertTriangle, Database } from 'lucide-react'
import { useOrchestrator } from '@/hooks/use-orchestrator'
import { api } from '@/lib/api'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { MessageList } from './message-list'
import { ChatInput } from './chat-input'
import { AgentPanel } from './agent-panel'
import type { PipelineStats } from '@/types/api'

interface ChatViewProps {
  sessionId: string | null
}

export function ChatView({ sessionId }: ChatViewProps) {
  const {
    messages,
    agents,
    streamingContent,
    isThinking,
    thinkingStatus,
    wsStatus,
    sendMessage,
  } = useOrchestrator(sessionId)

  const { data: stats } = useQuery({
    queryKey: ['stats'],
    queryFn: () => api.get<PipelineStats>('/stats'),
    staleTime: 30000,
  })

  const isEmpty = stats && stats.total_papers === 0

  if (!sessionId) {
    return (
      <div className="flex h-full items-center justify-center">
        <div className="text-center">
          <p className="text-sm text-muted-foreground">
            Select a session or create a new one to start researching.
          </p>
        </div>
      </div>
    )
  }

  return (
    <div className="flex h-full">
      {/* Chat area */}
      <div className="flex flex-1 flex-col min-w-0">
        {/* Connection status */}
        {wsStatus === 'disconnected' && (
          <div className="flex items-center gap-2 bg-destructive/10 px-4 py-2 text-xs text-destructive">
            <AlertTriangle className="h-3.5 w-3.5" />
            Disconnected — reconnecting...
          </div>
        )}
        {wsStatus === 'connecting' && (
          <div className="flex items-center gap-2 bg-muted px-4 py-2 text-xs text-muted-foreground">
            Connecting...
          </div>
        )}

        {/* Empty KB banner */}
        {isEmpty && (
          <div className="flex items-center gap-3 border-b border-border bg-muted/50 px-4 py-3">
            <Database className="h-4 w-4 text-muted-foreground" />
            <span className="text-xs text-muted-foreground">
              Your knowledge base is empty. Ingest papers first for better research results.
            </span>
            <Link to="/knowledge">
              <Button variant="outline" size="sm" className="text-xs h-7">
                Go to Knowledge Base
              </Button>
            </Link>
          </div>
        )}

        {/* Messages */}
        <MessageList
          messages={messages}
          streamingContent={streamingContent}
          isThinking={isThinking}
          thinkingStatus={thinkingStatus}
        />

        {/* Input */}
        <ChatInput
          onSend={sendMessage}
          disabled={wsStatus !== 'connected' || isThinking || !!streamingContent}
        />
      </div>

      {/* Agent panel */}
      <div className="hidden w-[320px] shrink-0 lg:block">
        <AgentPanel agents={agents} />
      </div>

      {/* Mobile agent count badge */}
      <div className="absolute bottom-20 right-4 lg:hidden">
        {agents.length > 0 && (
          <Badge variant="secondary" className="shadow-md">
            {agents.filter((a) => a.status === 'running' || a.status === 'pending').length} agents active
          </Badge>
        )}
      </div>
    </div>
  )
}
