import {
  createRouter,
  createRootRoute,
  createRoute,
} from '@tanstack/react-router'
import { AppShell } from '@/components/layout/app-shell'
import { ResearchPage } from '@/pages/research'
import { KnowledgePage } from '@/pages/knowledge'
import { SettingsPage } from '@/pages/settings'

const rootRoute = createRootRoute({
  component: AppShell,
})

const researchRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/',
  component: ResearchPage,
})

const knowledgeRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/knowledge',
  component: KnowledgePage,
})

const settingsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/settings',
  component: SettingsPage,
})

const routeTree = rootRoute.addChildren([
  researchRoute,
  knowledgeRoute,
  settingsRoute,
])

export const router = createRouter({ routeTree })

declare module '@tanstack/react-router' {
  interface Register {
    router: typeof router
  }
}
