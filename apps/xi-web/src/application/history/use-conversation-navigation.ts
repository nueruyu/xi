import { useRef, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { useSessionHistoryGateway } from '@/application/gateway-context'
import { recentRunWindowSize, type SessionSearchEntries } from '@/application/ports'
import { historyQueries, queryKeys } from '@/application/queries'
import {
  recordArchivedActivity,
  restoreDeferredMessages,
  type CachedSession,
} from '@/application/session-cache'
import type { Run } from '@/domain/run'
import type { Match } from './conversation-search'
import { conversationWindowBounds, type ConversationWindow } from './conversation-window'
import { loadArchivedRunActivity } from './load-archived-run-activity'

type SearchFocusTarget = Pick<Match, 'target' | 'query'>

type ConversationDestination =
  | { kind: 'earlier'; startRunId: string; focusRunId?: string }
  | { kind: 'later'; endBeforeRunId: string | null }
  | { kind: 'match'; window: ConversationWindow; focus: SearchFocusTarget }

interface ConversationNavigationRequest {
  destination: ConversationDestination
  requiredRunIds: readonly string[]
}

type NavigationState =
  | { status: 'idle' }
  | { status: 'loading'; request: ConversationNavigationRequest }
  | { status: 'failed'; request: ConversationNavigationRequest; message: string }

const latestWindow: ConversationWindow = { pinnedStartRunId: null, endBeforeRunId: null }
const contextRunsBeforeMatch = 3

export function useConversationNavigation(sessionId: string, runs: readonly Run[]) {
  const gateway = useSessionHistoryGateway()
  const client = useQueryClient()
  const snapshotKey = queryKeys.sessionSnapshot(sessionId)

  const [window, setWindow] = useState(latestWindow)
  const [searchFocusTarget, setSearchFocusTarget] = useState<SearchFocusTarget | null>(null)
  const [prependedRunFocus, setPrependedRunFocus] = useState<{ runId: string } | null>(null)
  const activeRequest = useRef<ConversationNavigationRequest | null>(null)
  const [navigation, setNavigation] = useState<NavigationState>({ status: 'idle' })
  const { start, end } = conversationWindowBounds(runs, window)

  async function readMissingRunHistory(requiredRunIds: readonly string[]) {
    const loaded = new Set(
      client.getQueryData<CachedSession>(snapshotKey)?.runIdsWithLoadedActivity,
    )
    const missing = requiredRunIds.filter((runId) => !loaded.has(runId))
    if (!missing.length) return

    const archive = await client.fetchQuery(
      historyQueries.archivedRunActivity(sessionId, missing, () =>
        loadArchivedRunActivity(missing, (runIds, after) =>
          gateway.readRunHistoryPage(sessionId, runIds, after),
        ),
      ),
    )
    const search = client.getQueryData<SessionSearchEntries>(
      queryKeys.conversationSearch(sessionId),
    )
    const events = search ? restoreDeferredMessages(archive.events, search.events) : archive.events
    client.setQueryData<CachedSession>(
      snapshotKey,
      (snapshot) => snapshot && recordArchivedActivity(snapshot, { ...archive, events }),
    )
  }

  function commitDestination(destination: ConversationDestination) {
    switch (destination.kind) {
      case 'earlier':
        setWindow((current) => ({ ...current, pinnedStartRunId: destination.startRunId }))
        if (destination.focusRunId) setPrependedRunFocus({ runId: destination.focusRunId })
        break
      case 'later':
        setWindow((current) => ({ ...current, endBeforeRunId: destination.endBeforeRunId }))
        break
      case 'match':
        setWindow(destination.window)
        setSearchFocusTarget(destination.focus)
        setPrependedRunFocus(null)
        break
    }
  }

  async function navigate(request: ConversationNavigationRequest) {
    activeRequest.current = request
    setNavigation({ status: 'loading', request })
    try {
      await readMissingRunHistory(request.requiredRunIds)
    } catch (error) {
      if (activeRequest.current !== request) return
      activeRequest.current = null
      setNavigation({
        status: 'failed',
        request,
        message: error instanceof Error ? error.message : 'Could not load history.',
      })
      return
    }

    // A superseded request can fill the cache, but it cannot move the reader.
    if (activeRequest.current !== request) return
    activeRequest.current = null
    setNavigation({ status: 'idle' })
    commitDestination(request.destination)
  }

  function showEarlier(focusAddedRun = false) {
    if (start === 0 || activeRequest.current) return
    const first = Math.max(0, start - recentRunWindowSize)
    void navigate({
      destination: {
        kind: 'earlier',
        startRunId: runs[first].id,
        focusRunId: focusAddedRun ? runs[start - 1].id : undefined,
      },
      requiredRunIds: runs.slice(first, start).map((run) => run.id),
    })
  }

  function showLater() {
    if (end === runs.length || activeRequest.current) return
    const nextEnd = end + recentRunWindowSize
    void navigate({
      destination: { kind: 'later', endBeforeRunId: runs[nextEnd]?.id ?? null },
      requiredRunIds: runs.slice(end, nextEnd).map((run) => run.id),
    })
  }

  function showMatch({ target, query }: Match) {
    const index = runs.findIndex((run) => run.id === target.runId)
    if (index < 0) return
    const first = Math.max(0, index - contextRunsBeforeMatch)
    const end = first + recentRunWindowSize
    void navigate({
      destination: {
        kind: 'match',
        window: { pinnedStartRunId: runs[first].id, endBeforeRunId: runs[end]?.id ?? null },
        focus: { target, query },
      },
      requiredRunIds: runs.slice(first, end).map((run) => run.id),
    })
  }

  function showLatest() {
    activeRequest.current = null
    setNavigation({ status: 'idle' })
    setWindow(latestWindow)
    setPrependedRunFocus(null)
    setSearchFocusTarget(null)
  }

  function pinWindow() {
    const firstRun = runs[start]
    if (!firstRun || window.pinnedStartRunId !== null) return
    setWindow((current) => ({ ...current, pinnedStartRunId: firstRun.id }))
  }

  const failure = navigation.status === 'failed' ? navigation : null
  return {
    bounds: { start, end },
    pinnedStartRunId: window.pinnedStartRunId,
    windowIncludesLatest: end === runs.length,
    searchFocusTarget,
    prependedRunFocus,
    loadingHistory: navigation.status === 'loading',
    historyFailure: failure && {
      message: failure.message,
      retry: () => {
        if (!activeRequest.current) void navigate(failure.request)
      },
    },
    showEarlier,
    showLater,
    showMatch,
    showLatest,
    pinWindow,
  }
}
