import { createRootRoute, createRoute, createRouter, useParams } from '@tanstack/react-router'
import { EnvironmentPage } from '@/presentation/environments'
import { HomePage, SessionPage } from '@/presentation/sessions'
import { Frame } from '@/presentation/shell'

const root = createRootRoute({ component: Frame })
const index = createRoute({ getParentRoute: () => root, path: '/', component: HomePage })
const environments = createRoute({ getParentRoute: () => root, path: '/environments', component: EnvironmentPage })
const session = createRoute({
  getParentRoute: () => root,
  path: '/sessions/$sessionId',
  component: SessionRoute,
})

function SessionRoute() {
  const { sessionId } = useParams({ from: '/sessions/$sessionId' })
  return <SessionPage key={sessionId} sessionId={sessionId} />
}

export const router = createRouter({ routeTree: root.addChildren([index, environments, session]) })

declare module '@tanstack/react-router' {
  interface Register { router: typeof router }
}
