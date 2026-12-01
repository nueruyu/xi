import { XiApiClient } from '@xi/api-client'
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
const api = new XiApiClient()
const environmentGateway = mock ? new MockEnvironmentGateway() : new HttpEnvironmentGateway(api)
const sessionGateways = mock
  ? createSessionSimulator(environmentGateway)
  : {
      sessions: new HttpSessionGateway(api),
      runs: new HttpRunGateway(api),
      history: new HttpSessionHistoryGateway(api),
      publications: new HttpPublicationGateway(api),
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
