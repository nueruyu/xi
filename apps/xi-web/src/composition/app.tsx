import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { RouterProvider } from '@tanstack/react-router'
import { EnvironmentProvider } from '@/application/environment'
import { SessionProvider } from '@/application/session'
import { HttpEnvironmentGateway, MockEnvironmentGateway } from '@/infrastructure/environments'
import { HttpSessionGateway, MockSessionGateway } from '@/infrastructure/sessions'
import { router } from './router'

const mock = import.meta.env.MODE === 'mock'
const environmentGateway = mock ? new MockEnvironmentGateway() : new HttpEnvironmentGateway()
const sessionGateway = mock ? new MockSessionGateway(environmentGateway) : new HttpSessionGateway()
const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <EnvironmentProvider gateway={environmentGateway}>
        <SessionProvider gateway={sessionGateway}>
          <RouterProvider router={router} />
        </SessionProvider>
      </EnvironmentProvider>
    </QueryClientProvider>
  )
}
