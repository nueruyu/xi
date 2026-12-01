import { useRef, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { useSessionHistoryGateway } from '@/application/gateway-context'
import type { SessionSnapshot } from '@/application/ports'
import { historyQueries, queryKeys } from '@/application/queries'
import { recordArchivedActivity, type CachedSession } from '@/application/session-cache'
import { loadRunActivity } from './load-run-activity'

interface PageNavigation {
  runIds: readonly string[]
  reveal: () => void
}

type NavigationState =
  | { status: 'idle' }
  | { status: 'loading' }
  | { status: 'failed'; message: string; page: PageNavigation }

export function useRunActivity(sessionId: string) {
  const gateway = useSessionHistoryGateway()
  const client = useQueryClient()
  const snapshotKey = queryKeys.sessionSnapshot(sessionId)
  const pendingNavigation = useRef<PageNavigation | null>(null)
  const [navigation, setNavigation] = useState<NavigationState>({ status: 'idle' })

  async function readMissingActivity(runIds: readonly string[]) {
    const loaded = new Set(client.getQueryData<CachedSession>(snapshotKey)?.loadedActivityRuns)
    const missing = runIds.filter((id) => !loaded.has(id))
    if (!missing.length) return

    const events = await client.fetchQuery(
      historyQueries.runActivity(sessionId, missing, () =>
        loadRunActivity((after) => gateway.getActivityPage(sessionId, after, missing)),
      ),
    )
    const searchIndex = client.getQueryData<SessionSnapshot>(
      queryKeys.conversationSearch(sessionId),
    )
    client.setQueryData<CachedSession>(snapshotKey, (snapshot) => {
      if (!snapshot) return snapshot
      return recordArchivedActivity(snapshot, missing, events, searchIndex?.events)
    })
  }

  async function navigate(page: PageNavigation) {
    pendingNavigation.current = page
    setNavigation({ status: 'loading' })
    try {
      await readMissingActivity(page.runIds)
    } catch (error) {
      if (pendingNavigation.current !== page) return
      pendingNavigation.current = null
      setNavigation({
        status: 'failed',
        message: error instanceof Error ? error.message : 'Could not load history.',
        page,
      })
      return
    }

    // A superseded request can fill the cache, but it cannot move the reader.
    if (pendingNavigation.current !== page) return
    pendingNavigation.current = null
    setNavigation({ status: 'idle' })
    page.reveal()
  }

  function openPage(page: PageNavigation) {
    if (!pendingNavigation.current) void navigate(page)
  }

  function openSearchResult(page: PageNavigation) {
    void navigate(page)
  }

  function cancelNavigation() {
    pendingNavigation.current = null
    setNavigation({ status: 'idle' })
  }

  const failure = navigation.status === 'failed' ? navigation : null
  return {
    openPage,
    openSearchResult,
    cancelNavigation,
    loading: navigation.status === 'loading',
    failure: failure && {
      message: failure.message,
      retry: () => openPage(failure.page),
    },
  }
}
