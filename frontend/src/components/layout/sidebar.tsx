import { Link, useRouterState } from '@tanstack/react-router'
import { MessageSquare, Database, Settings } from 'lucide-react'
import { cn } from '@/lib/utils'
import { useSessionStore } from '@/stores/session-store'

const navItems = [
  { to: '/' as const, label: 'Research', icon: MessageSquare },
  { to: '/knowledge' as const, label: 'Knowledge Base', icon: Database },
  { to: '/settings' as const, label: 'Settings', icon: Settings },
]

export function Sidebar() {
  const sidebarOpen = useSessionStore((s) => s.sidebarOpen)
  const router = useRouterState()
  const currentPath = router.location.pathname

  return (
    <aside
      className={cn(
        'flex flex-col border-r border-border bg-sidebar text-sidebar-foreground transition-all duration-200',
        sidebarOpen ? 'w-56' : 'w-14',
      )}
    >
      <div className="flex h-14 items-center border-b border-border px-4">
        {sidebarOpen && (
          <span className="text-sm font-semibold tracking-tight">arXiv Research</span>
        )}
      </div>
      <nav className="flex flex-1 flex-col gap-1 p-2">
        {navItems.map((item) => {
          const isActive =
            item.to === '/'
              ? currentPath === '/'
              : currentPath.startsWith(item.to)
          return (
            <Link
              key={item.to}
              to={item.to}
              className={cn(
                'flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors',
                isActive
                  ? 'bg-sidebar-accent text-sidebar-accent-foreground'
                  : 'text-sidebar-foreground/70 hover:bg-sidebar-accent/50 hover:text-sidebar-foreground',
              )}
            >
              <item.icon className="h-4 w-4 shrink-0" />
              {sidebarOpen && <span>{item.label}</span>}
            </Link>
          )
        })}
      </nav>
    </aside>
  )
}
