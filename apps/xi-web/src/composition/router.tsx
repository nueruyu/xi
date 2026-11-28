import {
  createRootRoute,
  createRoute,
  createRouter,
  lazyRouteComponent,
} from '@tanstack/react-router'
import { EnvironmentPage } from '@/presentation/environments'
import { Frame, HomePage } from '@/presentation/shell'

const root = createRootRoute({ component: Frame })
const index = createRoute({ getParentRoute: () => root, path: '/', component: HomePage })
const environments = createRoute({
  getParentRoute: () => root,
  path: '/environments',
  component: EnvironmentPage,
})
const session = createRoute({
  getParentRoute: () => root,
  path: '/sessions/$sessionId',
  component: lazyRouteComponent(() => import('./session-route'), 'SessionRoute'),
})

export const router = createRouter({ routeTree: root.addChildren([index, environments, session]) })

declare module '@tanstack/react-router' {
  interface Register {
    router: typeof router
  }
}
