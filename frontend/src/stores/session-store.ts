import { create } from 'zustand'

interface SessionStore {
  activeSessionId: string | null
  sidebarOpen: boolean
  setActiveSessionId: (id: string | null) => void
  toggleSidebar: () => void
  setSidebarOpen: (open: boolean) => void
}

export const useSessionStore = create<SessionStore>((set) => ({
  activeSessionId: null,
  sidebarOpen: true,
  setActiveSessionId: (id) => set({ activeSessionId: id }),
  toggleSidebar: () => set((s) => ({ sidebarOpen: !s.sidebarOpen })),
  setSidebarOpen: (open) => set({ sidebarOpen: open }),
}))
