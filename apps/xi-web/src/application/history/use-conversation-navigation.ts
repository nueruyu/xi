import { useRef, useState } from 'react'
import {
  recentRunCount,
  type ConversationPageInfo,
  type ConversationRequest,
} from '@/application/read-models'
import { useConversationNavigationQueries, type SearchIndexText } from '@/application/queries'
import type { Run } from '@/domain/run'
import type { Match } from './conversation-search'
import { runRangeBounds, type RunRange } from './run-range'

type SearchFocusTarget = Pick<Match, 'target' | 'query'>

type ConversationDestination =
  | { kind: 'earlier'; startRunId: string; focusRunId?: string }
  | { kind: 'later'; endBeforeRunId: string | null }
  | { kind: 'match'; range: RunRange; focus: SearchFocusTarget }

type ConversationNavigationRequest =
  | { destination: ConversationDestination; requiredRunIds: readonly string[] }
  | {
      page: ConversationRequest
      focus?: SearchFocusTarget
      focusAddedRun?: boolean
      matchText?: SearchIndexText
    }

type NavigationState =
  | { status: 'idle' }
  | { status: 'loading'; request: ConversationNavigationRequest }
  | { status: 'failed'; request: ConversationNavigationRequest; message: string }

const latestRunRange: RunRange = { pinnedStartRunId: null, endBeforeRunId: null }
const contextRunsBeforeMatch = 3

export function useConversationNavigation(
  sessionId: string,
  runs: readonly Run[],
  page?: ConversationPageInfo,
) {
  const queries = useConversationNavigationQueries(sessionId)

  const [range, setRange] = useState(latestRunRange)
  const [searchFocusTarget, setSearchFocusTarget] = useState<SearchFocusTarget | null>(null)
  const [prependedRunFocus, setPrependedRunFocus] = useState<{ runId: string } | null>(null)
  const activeRequest = useRef<ConversationNavigationRequest | null>(null)
  const [navigation, setNavigation] = useState<NavigationState>({ status: 'idle' })
  const { start, end } = page ? { start: 0, end: runs.length } : runRangeBounds(runs, range)
  const earlier = page ? page.firstRunNumber - 1 : start
  const later = page ? Math.max(0, page.totalRuns - earlier - runs.length) : runs.length - end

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

  async function navigate(request: ConversationNavigationRequest) {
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
    if (earlier === 0 || activeRequest.current) return
    if (page) {
      if (runs[0])
        void navigate({ page: { direction: 'before', anchor: runs[0].id }, focusAddedRun })
      return
    }
    const first = Math.max(0, start - recentRunCount)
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
    if (later === 0 || activeRequest.current) return
    if (page) {
      const last = runs.at(-1)
      if (last) void navigate({ page: { direction: 'after', anchor: last.id } })
      return
    }
    const nextEnd = end + recentRunCount
    void navigate({
      destination: { kind: 'later', endBeforeRunId: runs[nextEnd]?.id ?? null },
      requiredRunIds: runs.slice(end, nextEnd).map((run) => run.id),
    })
  }

  function showMatch({ target, query }: Match) {
    if (page) {
      const focus = { target, query }
      const entries = queries.searchEntries()
      const matchText = entries && {
        runs: entries.runs.filter((run) => run.id === target.runId),
        events:
          target.kind === 'event'
            ? entries.events.filter((event) => event.id === target.eventId)
            : [],
      }
      if (runs.some((run) => run.id === target.runId)) {
        if (matchText) queries.restoreSearchText(matchText)
        activeRequest.current = null
        setNavigation({ status: 'idle' })
        setSearchFocusTarget(focus)
        setPrependedRunFocus(null)
      } else {
        void navigate({ page: { direction: 'at', anchor: target.runId }, focus, matchText })
      }
      return
    }
    const index = runs.findIndex((run) => run.id === target.runId)
    if (index < 0) return
    const first = Math.max(0, index - contextRunsBeforeMatch)
    const end = first + recentRunCount
    void navigate({
      destination: {
        kind: 'match',
        range: { pinnedStartRunId: runs[first].id, endBeforeRunId: runs[end]?.id ?? null },
        focus: { target, query },
      },
      requiredRunIds: runs.slice(first, end).map((run) => run.id),
    })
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
