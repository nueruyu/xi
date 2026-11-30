import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { RouterProvider } from '@tanstack/react-router'
import { GatewayProvider } from '@/application/gateway-context'
import {
  browserEnvironmentDrafts,
  HttpEnvironmentGateway,
  MockEnvironmentGateway,
} from '@/infrastructure/environments'
import {
  HttpSessionGateway,
  HttpSessionHistoryGateway,
  HttpRunGateway,
  HttpPublicationGateway,
} from '@/infrastructure/session-api'
import { createSessionSimulator } from '@/infrastructure/session-simulator'
import { router } from './router'

const mock = import.meta.env.MODE === 'mock'
const environmentGateway = mock ? new MockEnvironmentGateway() : new HttpEnvironmentGateway()
const sessionGateways = mock
  ? createSessionSimulator(environmentGateway)
  : {
      sessions: new HttpSessionGateway(),
      runs: new HttpRunGateway(),
      history: new HttpSessionHistoryGateway(),
      publications: new HttpPublicationGateway(),
    }
const gateways = {
  environmentDrafts: browserEnvironmentDrafts(),
  environments: environmentGateway,
  ...sessionGateways,
}
const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <GatewayProvider value={gateways}>
        <RouterProvider router={router} />
      </GatewayProvider>
    </QueryClientProvider>
  )
}
