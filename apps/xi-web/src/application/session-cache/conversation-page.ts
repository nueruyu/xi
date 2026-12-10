import type { ConversationRequest, InitialConversationSnapshot } from '@/application/read-models'
import { isWorkspaceChange, type HistoryRecord } from '@/domain/history'
import { createJsonByteSizeEstimator } from '@/lib/json-byte-size'
import { retainInstructionText } from './message-text'
import { mergeRunHistoryRecords, restoreDeferredMessages, type CachedSession } from './snapshot'

const retainedBytes = 2 * 1024 * 1024
const retainedRuns = 200
const byteSize = createJsonByteSizeEstimator()

function latestWorkspaceChanges(events: readonly HistoryRecord[]) {
  const latest = new Map<string | null, HistoryRecord>()
  for (const event of events) {
    if (!isWorkspaceChange(event)) continue
    const repository = event.repository ?? null
    const previous = latest.get(repository)
    if (!previous || previous.id < event.id) latest.set(repository, event)
  }
  return new Set(latest.values())
}

function keepRunHistory(snapshot: CachedSession, ids: ReadonlySet<string>) {
  const workspace = latestWorkspaceChanges(snapshot.events)
  return {
    events: snapshot.events.filter((event) => ids.has(event.runId) || workspace.has(event)),
    runIdsWithLoadedHistory: snapshot.runIdsWithLoadedHistory.filter((id) => ids.has(id)),
    toolHistorySummaries: snapshot.toolHistorySummaries.filter((item) => ids.has(item.runId)),
  }
}

export function boundConversation(
  snapshot: CachedSession,
  trim?: 'start' | 'end',
  anchor?: string,
): CachedSession {
  const { runs, events, conversationPage } = snapshot
  const edge =
    trim ??
    (conversationPage.firstRunNumber + runs.length > conversationPage.totalRuns ? 'start' : 'end')
  const runWeights = new Map(runs.map((run) => [run.id, byteSize(run)]))
  for (const event of events) {
    const size = runWeights.get(event.runId)
    if (size !== undefined) runWeights.set(event.runId, size + byteSize(event))
  }
  let bytes = [...runWeights.values()].reduce((sum, size) => sum + size, 0)
  let start = 0
  let end = runs.length
  while (end - start > 1 && (bytes > retainedBytes || end - start > retainedRuns)) {
    const run = runs[edge === 'start' ? start : end - 1]
    if (run.id === anchor) break
    bytes -= runWeights.get(run.id) ?? 0
    if (edge === 'start') start++
    else end--
  }
  if (start === 0 && end === runs.length && events.every((event) => runWeights.has(event.runId))) {
    return snapshot
  }
  const retained = runs.slice(start, end)
  return {
    ...snapshot,
    ...keepRunHistory(snapshot, new Set(retained.map((run) => run.id))),
    runs: retained,
    conversationPage: {
      ...conversationPage,
      firstRunNumber: conversationPage.firstRunNumber + start,
    },
  }
}

function cached(snapshot: InitialConversationSnapshot): CachedSession {
  const { coveredRunIds, liveResumeCursor, ...data } = snapshot
  return {
    ...data,
    liveResumeCursor,
    runUpdateCursor: liveResumeCursor,
    runIdsWithLoadedHistory: coveredRunIds,
  }
}

export function reconcileInitialSnapshot(
  incoming: InitialConversationSnapshot,
  current?: CachedSession,
): CachedSession {
  const next = cached(incoming)
  const page = next.conversationPage
  if (!current) return boundConversation(next)
  const previous = current.conversationPage
  if (incoming.liveResumeCursor < current.runUpdateCursor) return current

  const atLatest = previous.firstRunNumber + current.runs.length > previous.totalRuns
  const fresh = new Map(next.runs.map((run) => [run.id, run]))
  let firstRunNumber = previous.firstRunNumber
  let runs = current.runs.map((run) => fresh.get(run.id) ?? run)
  if (atLatest) {
    const extra = Math.max(0, page.firstRunNumber - previous.firstRunNumber)
    const hasOverlap = page.firstRunNumber <= previous.firstRunNumber + current.runs.length
    runs = [...(hasOverlap ? runs.slice(0, extra) : []), ...next.runs]
    firstRunNumber = hasOverlap
      ? Math.min(firstRunNumber, page.firstRunNumber)
      : page.firstRunNumber
  }
  const ids = new Set(runs.map((run) => run.id))
  const refreshed = new Set(next.runIdsWithLoadedHistory)
  const preservedEvents = current.events.filter(
    (event) => !refreshed.has(event.runId) || event.id > incoming.liveResumeCursor,
  )
  const events = mergeRunHistoryRecords(
    preservedEvents,
    restoreDeferredMessages(next.events, current.events),
  )
  const combined: CachedSession = {
    ...next,
    events,
    runs: retainInstructionText(runs, current.runs),
    conversationPage: { ...page, firstRunNumber },
    liveResumeCursor: Math.max(incoming.liveResumeCursor, current.liveResumeCursor),
    runIdsWithLoadedHistory: [
      ...new Set([...current.runIdsWithLoadedHistory, ...next.runIdsWithLoadedHistory]),
    ],
    toolHistorySummaries: [
      ...current.toolHistorySummaries.filter((summary) => !refreshed.has(summary.runId)),
      ...next.toolHistorySummaries,
    ],
  }
  return boundConversation(
    { ...combined, ...keepRunHistory(combined, ids) },
    atLatest ? 'start' : 'end',
  )
}

export function mergeConversationPage(
  current: CachedSession,
  incoming: InitialConversationSnapshot,
  request: ConversationRequest,
): CachedSession {
  const page = incoming.conversationPage
  const previous = current.conversationPage
  const fresh = cached(incoming)
  const { direction } = request
  const prepend = direction === 'before'
  const append = direction === 'after'
  if ((prepend || append) && incoming.runs.length === 0) return current
  if (prepend && page.firstRunNumber + incoming.runs.length !== previous.firstRunNumber)
    return current
  if (append && previous.firstRunNumber + current.runs.length !== page.firstRunNumber)
    return current
  if (direction === 'latest') {
    // A navigation read and a live refresh can complete out of order.
    // Only the cursor of the last applied Run snapshot proves its freshness.
    if (incoming.liveResumeCursor < current.runUpdateCursor) return current
    const ids = new Set(fresh.runs.map((run) => run.id))
    const preserved = current.events.filter(
      (event) =>
        isWorkspaceChange(event) || (event.id > fresh.liveResumeCursor && ids.has(event.runId)),
    )
    return boundConversation({
      ...fresh,
      runs: retainInstructionText(fresh.runs, current.runs),
      events: mergeRunHistoryRecords(
        preserved,
        restoreDeferredMessages(fresh.events, current.events),
      ),
      liveResumeCursor: Math.max(current.liveResumeCursor, fresh.liveResumeCursor),
    })
  }

  const runs = prepend
    ? [...incoming.runs, ...current.runs]
    : append
      ? [...current.runs, ...incoming.runs]
      : incoming.runs
  const ids = new Set(runs.map((run) => run.id))
  const retained = keepRunHistory(current, ids)
  const firstRunNumber = append ? previous.firstRunNumber : page.firstRunNumber
  const merged: CachedSession = {
    ...current,
    runs: retainInstructionText(runs, current.runs),
    events: mergeRunHistoryRecords(retained.events, incoming.events),
    toolHistorySummaries: [
      ...new Map(
        [...fresh.toolHistorySummaries, ...retained.toolHistorySummaries].map((summary) => [
          summary.runId,
          summary,
        ]),
      ).values(),
    ],
    runIdsWithLoadedHistory: [
      ...new Set([...retained.runIdsWithLoadedHistory, ...fresh.runIdsWithLoadedHistory]),
    ],
    conversationPage: {
      ...previous,
      firstRunNumber,
      totalRuns: Math.max(previous.totalRuns, page.totalRuns),
    },
  }
  return boundConversation(
    merged,
    prepend ? 'end' : 'start',
    'anchor' in request ? request.anchor : undefined,
  )
}
