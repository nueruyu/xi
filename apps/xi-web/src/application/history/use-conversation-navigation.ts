import { useRef, useState } from 'react'
import { recentRunCount, type ConversationPageInfo } from '@/application/read-models'
import { useConversationNavigationQueries } from '@/application/queries'
import type { Run } from '@/domain/run'
import type { MessageMatch } from '@/application/conversation-search'
import type { RunRange } from './run-range'
import {
  planEarlierNavigation,
  planLaterNavigation,
  planMatchNavigation,
  getNavigationBounds,
  type ConversationDestination,
  type ConversationNavigationPlan,
  type SearchFocusTarget,
} from './navigation-plan'

type NavigationState =
  | { status: 'idle' }
  | { status: 'loading'; request: ConversationNavigationPlan }
  | { status: 'failed'; request: ConversationNavigationPlan; message: string }

const latestRunRange: RunRange = { pinnedStartRunId: null, endBeforeRunId: null }

export function useConversationNavigation(
  sessionId: string,
  runs: readonly Run[],
  page?: ConversationPageInfo,
) {
  const queries = useConversationNavigationQueries(sessionId)

  const [range, setRange] = useState(latestRunRange)
  const [searchFocusTarget, setSearchFocusTarget] = useState<SearchFocusTarget | null>(null)
  const [prependedRunFocus, setPrependedRunFocus] = useState<{ runId: string } | null>(null)
  const activeRequest = useRef<ConversationNavigationPlan | null>(null)
  const [navigation, setNavigation] = useState<NavigationState>({ status: 'idle' })
  const bounds = getNavigationBounds(runs, range, page)
  const { start, end, earlier, later } = bounds

  function commitDestination(destination: ConversationDestination) {
    switch (destination.kind) {
      case 'earlier':
        setRange((current) => ({ ...current, pinnedStartRunId: destination.startRunId }))
        if (destination.focusRunId) setPrependedRunFocus({ runId: destination.focusRunId })
        break
      case 'later':
        setRange((current) => ({ ...current, endBeforeRunId: destination.endBeforeRunId }))
        break
      case 'match':
        setRange(destination.range)
        setSearchFocusTarget(destination.focus)
        setPrependedRunFocus(null)
        break
    }
  }

  async function navigate(request: ConversationNavigationPlan) {
    activeRequest.current = request
    setNavigation({ status: 'loading', request })
    try {
      if ('page' in request) {
        const result = await queries.readPage(request.page)
        if (activeRequest.current !== request) return
        queries.mergePage(result, request.page, request.matchText)
        if (request.focusAddedRun && result.runs.length) {
          setPrependedRunFocus({ runId: result.runs.at(-1)!.id })
        }
        if (request.focus) {
          setSearchFocusTarget(request.focus)
          setPrependedRunFocus(null)
        }
      } else {
        await queries.readMissingRunHistory(request.requiredRunIds)
      }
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
    if ('destination' in request) commitDestination(request.destination)
  }

  function showEarlier(focusAddedRun = false) {
    if (activeRequest.current) return
    const plan = planEarlierNavigation(runs, bounds, page !== undefined, focusAddedRun)
    if (plan) void navigate(plan)
  }

  function showLater() {
    if (activeRequest.current) return
    const plan = planLaterNavigation(runs, bounds, page !== undefined)
    if (plan) void navigate(plan)
  }

  function showMatch(match: MessageMatch) {
    const plan = planMatchNavigation(
      runs,
      page !== undefined,
      match,
      page && queries.searchEntries(),
    )
    if (!plan) return
    if (plan.kind === 'navigate') {
      void navigate(plan.request)
      return
    }
    if (plan.matchText) queries.restoreSearchText(plan.matchText)
    activeRequest.current = null
    setNavigation({ status: 'idle' })
    setSearchFocusTarget(plan.focus)
    setPrependedRunFocus(null)
  }

  function showLatest() {
    activeRequest.current = null
    setNavigation({ status: 'idle' })
    setRange(latestRunRange)
    setPrependedRunFocus(null)
    setSearchFocusTarget(null)
    if (page && later > 0) void navigate({ page: { direction: 'latest' } })
  }

  function pinRunRange() {
    const firstRun = runs[start]
    if (!firstRun || range.pinnedStartRunId !== null) return
    setRange((current) => ({ ...current, pinnedStartRunId: firstRun.id }))
  }

  const failure = navigation.status === 'failed' ? navigation : null
  return {
    bounds: { start, end },
    pinnedStartRunId: range.pinnedStartRunId,
    rangeIncludesLatest: later === 0,
    paged: page !== undefined,
    rangeStartIndex: earlier,
    earlierCount: Math.min(earlier, recentRunCount),
    laterCount: Math.min(later, recentRunCount),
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
    pinRunRange,
  }
}
