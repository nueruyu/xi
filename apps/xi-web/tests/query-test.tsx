import { cleanup } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { createHttpXiApi, type XiApi } from '@xi/api-client'
import type { ReactNode } from 'react'
import { afterEach, vi } from 'vitest'
import { ApiProvider } from '@/application/api-context'

const clients = new Set<QueryClient>()

afterEach(() => {
  cleanup()
  for (const client of clients) client.clear()
  clients.clear()
  vi.useRealTimers()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  window.sessionStorage.clear()
  window.localStorage.clear()
})

export function testApi(respond: (url: URL, init?: RequestInit) => Response | Promise<Response>) {
  return createHttpXiApi({
    fetch: async (input, init) => respond(new URL(String(input), 'http://localhost'), init),
  })
}

export function queryTest(api: XiApi) {
  const client = new QueryClient({
    defaultOptions: {
      queries: { retry: false, gcTime: Infinity },
      mutations: { retry: false, gcTime: Infinity },
    },
  })
  clients.add(client)
  function Wrapper({ children }: { children: ReactNode }) {
    return (
      <QueryClientProvider client={client}>
        <ApiProvider value={api}>{children}</ApiProvider>
      </QueryClientProvider>
    )
  }
  return { client, Wrapper }
}
