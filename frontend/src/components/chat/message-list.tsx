import { useEffect, useRef } from 'react'
import { Loader2 } from 'lucide-react'
import { ScrollArea } from '@/components/ui/scroll-area'
import { MessageBubble, StreamingBubble } from './message-bubble'
import type { ChatMessage } from '@/types/api'

interface MessageListProps {
  messages: ChatMessage[]
  streamingContent: string
  isThinking: boolean
  thinkingStatus: string
}

export function MessageList({
  messages,
  streamingContent,
  isThinking,
  thinkingStatus,
}: MessageListProps) {
  const bottomRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages.length, streamingContent, isThinking])

  return (
    <ScrollArea className="flex-1">
      <div className="flex flex-col gap-4 p-4">
        {messages.map((msg) => (
          <MessageBubble key={msg.id} message={msg} />
        ))}
        {isThinking && (
          <div className="flex items-center gap-2 text-sm text-muted-foreground mr-auto">
            <Loader2 className="h-4 w-4 animate-spin" />
            <span>{thinkingStatus || 'Thinking...'}</span>
          </div>
        )}
        {streamingContent && <StreamingBubble content={streamingContent} />}
        <div ref={bottomRef} />
      </div>
    </ScrollArea>
  )
}
