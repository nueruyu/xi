import { createHttpXiApi } from '@xi/api-client'
import { createMockXiApi } from '@xi/api-client/mock'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { RouterProvider } from '@tanstack/react-router'
import { ApiProvider } from '@/application/api-context'
import { ConversationSearchWorkerProvider } from '@/application/conversation-search'
import { InstructionDraftProvider } from '@/application/run'
import { createConversationSearchWorker } from '@/infrastructure/history'
import { browserInstructionDrafts } from '@/infrastructure/instructions'
import { EnvironmentDraftProvider } from '@/application/environment'
import { browserEnvironmentDrafts } from '@/infrastructure/environments'
import { router } from './router'

const api = import.meta.env.MODE === 'mock' ? createMockXiApi() : createHttpXiApi()
const environmentDrafts = browserEnvironmentDrafts()
const instructionDrafts = browserInstructionDrafts()
const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <ApiProvider value={api}>
        <EnvironmentDraftProvider value={environmentDrafts}>
          <InstructionDraftProvider value={instructionDrafts}>
            <ConversationSearchWorkerProvider value={createConversationSearchWorker}>
              <RouterProvider router={router} />
            </ConversationSearchWorkerProvider>
          </InstructionDraftProvider>
        </EnvironmentDraftProvider>
      </ApiProvider>
    </QueryClientProvider>
  )
}
