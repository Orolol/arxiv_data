import { useSessionStore } from '@/stores/session-store'
import { Sheet, SheetContent, SheetTrigger } from '@/components/ui/sheet'
import { Button } from '@/components/ui/button'
import { List } from 'lucide-react'
import { SessionList } from '@/components/chat/session-list'
import { ChatView } from '@/components/chat/chat-view'

export function ResearchPage() {
  const { activeSessionId, setActiveSessionId } = useSessionStore()

  return (
    <div className="flex h-full">
      {/* Desktop session sidebar */}
      <div className="hidden w-56 shrink-0 border-r border-border md:block">
        <SessionList
          activeSessionId={activeSessionId}
          onSelect={setActiveSessionId}
        />
      </div>

      {/* Mobile session sheet */}
      <div className="absolute left-2 top-16 z-10 md:hidden">
        <Sheet>
          <SheetTrigger asChild>
            <Button variant="outline" size="icon" className="h-8 w-8">
              <List className="h-4 w-4" />
            </Button>
          </SheetTrigger>
          <SheetContent side="left" className="w-64 p-0">
            <SessionList
              activeSessionId={activeSessionId}
              onSelect={setActiveSessionId}
            />
          </SheetContent>
        </Sheet>
      </div>

      {/* Chat view */}
      <div className="relative flex-1">
        <ChatView sessionId={activeSessionId} />
      </div>
    </div>
  )
}
