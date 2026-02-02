import { useRouterState } from '@tanstack/react-router'
import { PanelLeftClose, PanelLeftOpen } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { useSessionStore } from '@/stores/session-store'

const titles: Record<string, string> = {
  '/': 'Research Chat',
  '/knowledge': 'Knowledge Base',
  '/settings': 'Settings',
}

export function Header() {
  const router = useRouterState()
  const path = router.location.pathname
  const title = titles[path] ?? 'Research'
  const { sidebarOpen, toggleSidebar } = useSessionStore()

  return (
    <header className="flex h-14 items-center gap-3 border-b border-border bg-background px-4">
      <Button
        variant="ghost"
        size="icon"
        onClick={toggleSidebar}
        className="h-8 w-8"
      >
        {sidebarOpen ? (
          <PanelLeftClose className="h-4 w-4" />
        ) : (
          <PanelLeftOpen className="h-4 w-4" />
        )}
      </Button>
      <h1 className="text-sm font-semibold">{title}</h1>
    </header>
  )
}
