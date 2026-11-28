import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { RouterProvider } from '@tanstack/react-router'
import { EnvironmentProvider } from '@/application/environment'
import { WorkbenchProvider } from '@/application/workbench'
import { HttpEnvironmentGateway, MockEnvironmentGateway } from '@/infrastructure/environments'
import { HttpSessionGateway, MockSessionGateway } from '@/infrastructure/sessions'
import { router } from './router'

const mock = import.meta.env.MODE === 'mock'
const environmentGateway = mock ? new MockEnvironmentGateway() : new HttpEnvironmentGateway()
const workbenchGateway = mock
  ? new MockSessionGateway(environmentGateway)
  : new HttpSessionGateway()
const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <EnvironmentProvider gateway={environmentGateway}>
        <WorkbenchProvider gateway={workbenchGateway}>
          <RouterProvider router={router} />
        </WorkbenchProvider>
      </EnvironmentProvider>
    </QueryClientProvider>
  )
}
