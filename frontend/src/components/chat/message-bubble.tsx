import Markdown from 'react-markdown'
import { Badge } from '@/components/ui/badge'
import { cn } from '@/lib/utils'
import type { ChatMessage } from '@/types/api'

interface MessageBubbleProps {
  message: ChatMessage
}

export function MessageBubble({ message }: MessageBubbleProps) {
  const isUser = message.role === 'user'

  return (
    <div
      className={cn(
        'flex flex-col gap-1 max-w-[85%]',
        isUser ? 'ml-auto items-end' : 'mr-auto items-start',
      )}
    >
      <div
        className={cn(
          'rounded-lg px-4 py-2.5 text-sm',
          isUser
            ? 'bg-primary text-primary-foreground'
            : 'bg-muted text-foreground',
        )}
      >
        {isUser ? (
          <p className="whitespace-pre-wrap">{message.content}</p>
        ) : (
          <div className="prose prose-sm dark:prose-invert max-w-none [&>*:first-child]:mt-0 [&>*:last-child]:mb-0">
            <Markdown>{message.content}</Markdown>
          </div>
        )}
      </div>
      {(message.citations?.length ?? 0) > 0 && (
        <div className="flex flex-wrap gap-1 px-1">
          {(message.citations ?? []).map((c, i) => (
            <Badge
              key={i}
              variant="outline"
              className="text-xs cursor-default"
              title={c.excerpt}
            >
              [{c.arxiv_id}] {c.title.slice(0, 40)}
              {c.title.length > 40 ? '...' : ''}
            </Badge>
          ))}
        </div>
      )}
    </div>
  )
}

interface StreamingBubbleProps {
  content: string
}

export function StreamingBubble({ content }: StreamingBubbleProps) {
  return (
    <div className="flex flex-col gap-1 max-w-[85%] mr-auto items-start">
      <div className="rounded-lg px-4 py-2.5 text-sm bg-muted text-foreground">
        <div className="prose prose-sm dark:prose-invert max-w-none [&>*:first-child]:mt-0 [&>*:last-child]:mb-0">
          <Markdown>{content}</Markdown>
          <span className="inline-block w-1.5 h-4 bg-foreground/50 animate-pulse ml-0.5" />
        </div>
      </div>
    </div>
  )
}
