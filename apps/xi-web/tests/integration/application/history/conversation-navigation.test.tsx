// @vitest-environment jsdom

import { act, renderHook, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import { expect, it, vi } from 'vitest'
import {
  ConversationSearcherProvider,
  searchMessages,
  useConversationSearch,
  type ConversationSearcher,
} from '@/application/conversation-search'
import { useLiveHistory, useSessionConversation } from '@/application/history'
import type { HistoryRecord, ToolHistorySummary } from '@/domain/history'
import type { Run } from '@/domain/run'
import { queryTest, testApi } from '../../../query-test'
import { wireConversationPage, wireEvent, wireRun, wireSession } from '../../../api-fixtures'

const noRuns: readonly Run[] = []
const noEvents: readonly HistoryRecord[] = []
const noSummaries: readonly ToolHistorySummary[] = []

function useConversation() {
  const query = useLiveHistory('s')
  const runs = query.data?.runs ?? noRuns
  const events = query.data?.events ?? noEvents
  const navigation = useSessionConversation(
    's',
    runs,
    events,
    query.data?.toolHistorySummaries ?? noSummaries,
    query.data?.conversationPage,
  )
  return { query, navigation, runs, events }
}

function localSearcher(): ConversationSearcher {
  let messages: Parameters<ConversationSearcher['setMessages']>[0] = []
  const cache = new Map<string, string>()
  return {
    setMessages(next) {
      messages = next
    },
    search(query, limit, onMatches) {
      onMatches(searchMessages(messages, query, limit, cache))
      return () => {}
    },
    close() {},
  }
}

function searchTest(api: ReturnType<typeof testApi>) {
  api.history.streamEvents = vi.fn(() => () => {})
  const { Wrapper } = queryTest(api)
  function Providers({ children }: { children: ReactNode }) {
    return (
      <Wrapper>
        <ConversationSearcherProvider value={localSearcher}>
          {children}
        </ConversationSearcherProvider>
      </Wrapper>
    )
  }
  function useSearch({ open, term, limit }: { open: boolean; term: string; limit: number }) {
    const conversation = useConversation()
    const search = useConversationSearch(
      's',
      conversation.runs,
      conversation.events,
      open,
      term,
      limit,
      conversation.navigation.earlierCount > 0 || conversation.navigation.laterCount > 0,
    )
    return { ...conversation, search }
  }
  return { Providers, useSearch }
}

it('retries missing archived text and keeps it when navigating to the matching run', async () => {
  const runs = Array.from({ length: 60 }, (_, i) => wireRun('r' + i, 'completed'))
  const events = runs.map((run, i) => ({
    ...wireEvent(i + 1, 'completed'),
    run_id: run.id,
    text: i < 10 ? '' : 'Completed',
    text_deferred: i < 10,
  }))
  let reads = 0
  const pageReads: string[] = []
  const api = testApi((url) => {
    if (url.pathname.endsWith('/conversation')) {
      if (url.searchParams.get('run_page') === 'at')
        pageReads.push(url.searchParams.get('run_anchor') ?? '')
      return Response.json(wireConversationPage(wireSession, runs, events, url.searchParams))
    }
    if (url.pathname.endsWith('/search-index')) return Response.json({ runs, events })
    if (url.pathname.endsWith('/message-characters')) {
      return Response.json(
        Object.fromEntries(url.searchParams.getAll('ids').map((id) => [id, null])),
      )
    }
    if (url.pathname.endsWith('/message-bodies')) {
      const ids = url.searchParams.getAll('ids')
      expect(ids).toHaveLength(10)
      if (++reads === 1) {
        return Response.json({ detail: 'History is temporarily unavailable' }, { status: 503 })
      }
      return Response.json(
        Object.fromEntries(
          ids.map((id) => [id, id === '1' ? 'Archived **migration** decision' : 'Older answer']),
        ),
      )
    }
    throw new Error('Unexpected request: ' + url)
  })
  const { Providers, useSearch } = searchTest(api)
  const { result, rerender } = renderHook(useSearch, {
    wrapper: Providers,
    initialProps: { open: false, term: '', limit: 20 },
  })
  await waitFor(() => expect(result.current.runs).toHaveLength(50))
  expect(pageReads).toEqual([])
  expect(reads).toBe(0)
  rerender({ open: true, term: 'migration decision', limit: 20 })
  await waitFor(() => {
    expect(result.current.search.historyError).toBe('History is temporarily unavailable')
  })
  act(() => result.current.search.retryHistory())
  await waitFor(() => expect(result.current.search.matches).toHaveLength(1))
  const match = result.current.search.matches[0]
  expect(match.target).toEqual({ kind: 'event', runId: 'r0', eventId: 1 })
  act(() => result.current.navigation.showMatch(match))
  await waitFor(() =>
    expect(result.current.navigation.searchFocusTarget?.target).toEqual(match.target),
  )
  expect(pageReads).toEqual(['r0'])
  expect(result.current.events.find((event) => event.id === 1)?.text).toBe(
    'Archived **migration** decision',
  )
  expect(reads).toBe(2)
})

it('ignores a late conversation page after jumping to the latest runs', async () => {
  const runs = Array.from({ length: 60 }, (_, i) => wireRun('r' + i, 'completed'))
  let release!: (response: Response) => void
  const pending = new Promise<Response>((resolve) => {
    release = resolve
  })
  const archive = vi.fn(() => pending)
  const api = testApi((url) => {
    if (url.pathname.endsWith('/conversation')) {
      if (url.searchParams.get('run_page') === 'before') return archive()
      return Response.json(wireConversationPage(wireSession, runs, [], url.searchParams))
    }
    throw new Error('Unexpected request: ' + url)
  })
  api.history.streamEvents = vi.fn(() => () => {})
  const { Wrapper } = queryTest(api)
  const { result } = renderHook(useConversation, { wrapper: Wrapper })
  await waitFor(() => expect(result.current.navigation.earlierCount).toBe(10))
  act(() => result.current.navigation.showEarlier())
  await waitFor(() => expect(archive).toHaveBeenCalledTimes(1))
  act(() => result.current.navigation.showLatest())
  await act(async () => {
    release(
      Response.json(
        wireConversationPage(
          wireSession,
          runs,
          [],
          new URLSearchParams({ run_page: 'before', run_anchor: 'r10' }),
        ),
      ),
    )
    await pending
  })
  expect(result.current.navigation.earlierCount).toBe(10)
  expect(result.current.navigation.rangeIncludesLatest).toBe(true)
  expect(result.current.navigation.runsInRange[0].id).toBe('r10')
})

it('reuses archived character summaries and requests only plausible message bodies', async () => {
  const runs = Array.from({ length: 110 }, (_, i) => wireRun('r' + i, 'completed'))
  const events = runs.map((run, i) => ({
    ...wireEvent(i + 1, 'completed'),
    run_id: run.id,
    text: i < 20 ? '' : 'Recent work',
    text_deferred: i < 20,
  }))
  let inventories = 0
  const bodies: string[][] = []
  const api = testApi((url) => {
    if (url.pathname.endsWith('/conversation'))
      return Response.json(wireConversationPage(wireSession, runs, events, url.searchParams))
    if (url.pathname.endsWith('/search-index')) return Response.json({ runs, events })
    if (url.pathname.endsWith('/message-characters')) {
      if (++inventories === 1) {
        return Response.json({ detail: 'Archive unavailable' }, { status: 503 })
      }
      return Response.json(
        Object.fromEntries(
          url.searchParams.getAll('ids').map((id) => [id, id === '1' ? 'deilmopry' : 'abc']),
        ),
      )
    }
    if (url.pathname.endsWith('/message-bodies')) {
      const ids = url.searchParams.getAll('ids')
      bodies.push(ids)
      return Response.json(
        Object.fromEntries(ids.map((id) => [id, id === '1' ? 'Re**deploy**' : 'abc'])),
      )
    }
    throw new Error('Unexpected request: ' + url)
  })
  const { Providers, useSearch } = searchTest(api)
  const { result, rerender } = renderHook(useSearch, {
    wrapper: Providers,
    initialProps: { open: false, term: '', limit: 20 },
  })
  await waitFor(() => expect(result.current.runs).toHaveLength(50))
  rerender({ open: true, term: 'recent', limit: 20 })
  await waitFor(() => expect(result.current.search.matches).toHaveLength(21))
  rerender({ open: true, term: 'recent', limit: 60 })
  await waitFor(() => expect(result.current.search.matches).toHaveLength(61))
  expect(inventories).toBe(0)
  rerender({ open: true, term: 'quartz', limit: 20 })
  await waitFor(() => expect(result.current.search.historyError).toBe('Archive unavailable'))
  act(() => result.current.search.retryHistory())
  await waitFor(() => expect(result.current.search.needsHistory).toBe(false))
  expect(result.current.search.matches).toEqual([])
  expect(bodies).toEqual([])
  rerender({ open: true, term: 'redeploy', limit: 20 })
  await waitFor(() => expect(result.current.search.matches).toHaveLength(1))
  expect(result.current.search.matches[0].target).toEqual({
    kind: 'event',
    runId: 'r0',
    eventId: 1,
  })
  expect(inventories).toBe(2)
  expect(bodies).toEqual([['1']])
})

it('hydrates an archived follow-up once and retains the full Markdown on refresh', async () => {
  const full = 'Review **archived** [decision](https://example.org)'
  const runs = Array.from({ length: 60 }, (_, i) => ({
    ...wireRun('r' + i, 'completed'),
    follow_ups: i ? [] : [{ id: 'f', prompt: 'Preview', prompt_ref: 'f', delivered: true }],
  }))
  const events = [{ ...wireEvent(7, 'follow_up_accepted'), run_id: 'r0', text: '', detail: 'f' }]
  let bodies = 0
  let snapshots = 0
  const api = testApi((url, init) => {
    if (url.pathname.endsWith('/conversation')) {
      snapshots++
      return Response.json(wireConversationPage(wireSession, runs, events, url.searchParams))
    }
    if (url.pathname.endsWith('/search-index')) return Response.json({ runs, events })
    if (url.pathname.endsWith('/instruction-text')) {
      const request = JSON.parse(String(init?.body))
      expect(request.ids).toEqual(['f'])
      if (request.characters_only) {
        expect(request.bucketed).toBe(true)
        return Response.json({ f: 'acdeghilmnoprstvwx' })
      }
      bodies++
      return Response.json({ f: full })
    }
    throw new Error('Unexpected request: ' + url)
  })
  const { Providers, useSearch } = searchTest(api)
  const { result, rerender } = renderHook(useSearch, {
    wrapper: Providers,
    initialProps: { open: false, term: '', limit: 20 },
  })
  await waitFor(() => expect(result.current.runs).toHaveLength(50))
  rerender({ open: true, term: 'archived decision', limit: 20 })
  await waitFor(() => expect(result.current.search.matches).toHaveLength(1))
  const match = result.current.search.matches[0]
  expect(match.target).toEqual({ kind: 'event', runId: 'r0', eventId: 7 })
  act(() => result.current.navigation.showMatch(match))
  await waitFor(() =>
    expect(result.current.navigation.searchFocusTarget?.target).toEqual(match.target),
  )
  await act(async () => {
    await result.current.query.refetch()
  })
  await waitFor(() => expect(result.current.runs[0].followUps[0].prompt).toBe(full))
  expect(result.current.runs[0].followUps[0].promptRef).toBeUndefined()
  expect(result.current.events.some((event) => event.id === 7)).toBe(true)
  expect(snapshots).toBeGreaterThan(1)
  expect(bodies).toBe(1)
})

it('retries a latest navigation when a newer live refresh finishes first', async () => {
  let runs = Array.from({ length: 120 }, (_, i) =>
    wireRun('r' + i, i === 119 ? 'running' : 'completed'),
  )
  const events = [{ ...wireEvent(1, 'started'), run_id: 'r119' }]
  let latestReads = 0
  let release!: (response: Response) => void
  const pending = new Promise<Response>((resolve) => {
    release = resolve
  })
  let stale!: Response
  const api = testApi((url) => {
    if (url.pathname.endsWith('/conversation')) {
      const response = Response.json(
        wireConversationPage(wireSession, runs, events, url.searchParams),
      )
      if (url.searchParams.get('run_page') === 'latest' && ++latestReads === 2) {
        stale = response
        return pending
      }
      return response
    }
    throw new Error('Unexpected request: ' + url)
  })
  api.history.streamEvents = vi.fn(() => () => {})
  const { Wrapper } = queryTest(api)
  const { result } = renderHook(useConversation, { wrapper: Wrapper })
  await waitFor(() => expect(result.current.runs.at(-1)?.status).toBe('running'))
  act(() =>
    result.current.navigation.showMatch({
      target: { kind: 'prompt', runId: 'r0' },
      runIndex: 0,
      speaker: 'You',
      query: 'r0',
      excerpt: 'r0',
    }),
  )
  await waitFor(() => expect(result.current.runs[0]?.id).toBe('r0'))
  act(() => result.current.navigation.showLatest())
  await waitFor(() => expect(latestReads).toBe(2))
  runs = [...runs.slice(0, -1), wireRun('r119', 'completed')]
  events.push({ ...wireEvent(2, 'completed'), run_id: 'r119' })
  await act(async () => {
    await result.current.query.refetch()
  })
  await waitFor(() => expect(result.current.query.data?.runUpdateCursor).toBe(2))
  expect(result.current.runs[0]?.id).toBe('r0')
  await act(async () => {
    release(stale)
    await pending
  })
  await waitFor(() => expect(result.current.navigation.rangeIncludesLatest).toBe(true))
  expect(latestReads).toBe(4)
  expect(result.current.runs.at(-1)?.status).toBe('completed')
  expect(result.current.query.data?.conversationPage.current).toBeUndefined()
  expect(result.current.events.at(-1)?.kind).toBe('completed')
})
