import { useRef, useState } from 'react'
import type { ConversationPageInfo } from '@/application/read-models'
import { useConversationNavigationQueries } from '@/application/queries'
import type { Run } from '@/domain/run'
import type { MessageMatch } from '@/application/conversation-search'
import {
  planEarlierNavigation,
  planLaterNavigation,
  planMatchNavigation,
  getNavigationBounds,
  type ConversationNavigationPlan,
  type SearchFocusTarget,
} from './navigation-plan'

const navigationReadAttempts = 2

type NavigationState =
  | { status: 'idle' }
  | { status: 'loading'; request: ConversationNavigationPlan }
  | { status: 'failed'; request: ConversationNavigationPlan; message: string }

export function useConversationNavigation(
  sessionId: string,
  runs: readonly Run[],
  page?: ConversationPageInfo,
) {
  const queries = useConversationNavigationQueries(sessionId)

  const [searchFocusTarget, setSearchFocusTarget] = useState<SearchFocusTarget | null>(null)
  const [prependedRunFocus, setPrependedRunFocus] = useState<{ runId: string } | null>(null)
  const activeRequest = useRef<ConversationNavigationPlan | null>(null)
  const [navigation, setNavigation] = useState<NavigationState>({ status: 'idle' })
  const bounds = getNavigationBounds(runs, page)
  const { earlier, later } = bounds

  async function navigate(request: ConversationNavigationPlan) {
    activeRequest.current = request
    setNavigation({ status: 'loading', request })
    try {
      for (let attempt = 0; attempt < navigationReadAttempts; attempt++) {
        const result = await queries.readPage(request.page)
        if (activeRequest.current !== request) return
        if (!queries.mergePage(result, request.page, request.matchText)) continue
        if (request.focusAddedRun && result.runs.length) {
          setPrependedRunFocus({ runId: result.runs.at(-1)!.id })
        }
        if (request.focus) {
          setSearchFocusTarget(request.focus)
          setPrependedRunFocus(null)
        }
        activeRequest.current = null
        setNavigation({ status: 'idle' })
        return
      }
      throw new Error('Conversation changed while loading. Try again.')
    } catch (error) {
      if (activeRequest.current !== request) return
      activeRequest.current = null
      setNavigation({
        status: 'failed',
        request,
        message: error instanceof Error ? error.message : 'Could not load history.',
      })
    }
  }

  function showEarlier(focusAddedRun = false) {
    if (activeRequest.current) return
    const plan = planEarlierNavigation(runs, bounds, focusAddedRun)
    if (plan) void navigate(plan)
  }

  function showLater() {
    if (activeRequest.current) return
    const plan = planLaterNavigation(runs, bounds)
    if (plan) void navigate(plan)
  }

  function showMatch(match: MessageMatch) {
    const plan = planMatchNavigation(runs, match, queries.searchEntries())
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
    setPrependedRunFocus(null)
    setSearchFocusTarget(null)
    if (later > 0) void navigate({ page: { direction: 'latest' } })
  }

  const failure = navigation.status === 'failed' ? navigation : null
  return {
    rangeIncludesLatest: later === 0,
    rangeStartIndex: earlier,
    earlierCount: earlier,
    laterCount: later,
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
  }
}
