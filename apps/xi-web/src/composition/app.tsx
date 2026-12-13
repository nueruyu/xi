import { createHttpXiApi } from '@xi/api-client'
import { createMockXiApi } from '@xi/api-client/mock'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { RouterProvider } from '@tanstack/react-router'
import { ApiProvider } from '@/application/api-context'
import { ConversationSearcherProvider } from '@/application/conversation-search'
import { InstructionComposerStoreProvider } from '@/application/run'
import { createConversationSearchWorker } from '@/infrastructure/history'
import { createBrowserInstructionComposerStore } from '@/infrastructure/instructions'
import { EnvironmentDraftProvider } from '@/application/environment'
import { browserEnvironmentDrafts } from '@/infrastructure/environments'
import { UiPreferencesProvider } from '@/application/ui-preferences'
import { browserUiPreferences } from '@/infrastructure/ui-preferences'
import { router } from './router'

const api = import.meta.env.MODE === 'mock' ? createMockXiApi() : createHttpXiApi()
const environmentDrafts = browserEnvironmentDrafts()
const instructionComposerStore = createBrowserInstructionComposerStore()
const uiPreferences = browserUiPreferences()
const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <ApiProvider value={api}>
        <EnvironmentDraftProvider value={environmentDrafts}>
          <InstructionComposerStoreProvider value={instructionComposerStore}>
            <ConversationSearcherProvider value={createConversationSearchWorker}>
              <UiPreferencesProvider value={uiPreferences}>
                <RouterProvider router={router} />
              </UiPreferencesProvider>
            </ConversationSearcherProvider>
          </InstructionComposerStoreProvider>
        </EnvironmentDraftProvider>
      </ApiProvider>
    </QueryClientProvider>
  )
}
