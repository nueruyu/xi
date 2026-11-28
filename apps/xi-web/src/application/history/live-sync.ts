import type { QueryClient } from '@tanstack/react-query'
import { queryKeys } from '@/application/queries'
import {
  refreshRuns,
  type CachedSession,
  type SessionDetail,
  type WorkbenchGateway,
} from '@/application/workbench'
import { appendActivity, retainLoadedTools } from './activity'
import { retainInstructionText } from './message-text'

export const runTransitions = new Set([
  'queued',
  'started',
  'stopping',
  'stopped',
  'cancelled',
  'completed',
  'failed',
  'interrupted',
  'follow_up_accepted',
  'follow_up_delivered',
])

export function reconcileSnapshot(snapshot: SessionDetail, current?: CachedSession): CachedSession {
  const cursor = snapshot.events.at(-1)?.id ?? 0
  const events = snapshot.events.slice()
  if (current && events.some((event) => event.textDeferred)) {
    const loaded = new Map(
      current.events
        .filter(
          (e) =>
            (!e.textDeferred || e.searchCharacters !== undefined) &&
            (e.kind === 'text' || e.kind === 'completed'),
        )
        .map((e) => [e.id, e]),
    )
    for (let i = 0; i < events.length; i++) {
      if (events[i].textDeferred) events[i] = loaded.get(events[i].id) ?? events[i]
    }
  }
  const pending = current?.events.filter((event) => event.id > cursor) ?? []
  const newerRuns = current?.runsCursor !== undefined && current.runsCursor > cursor
  return {
    ...snapshot,
    runs: newerRuns
      ? current.runs
      : current
        ? retainInstructionText(snapshot.runs, current.runs)
        : snapshot.runs,
    runsCursor: newerRuns ? current.runsCursor : cursor,
    events: pending.reduce(
      appendActivity,
      current ? retainLoadedTools(events, current.events) : events,
    ),
  }
}

export async function catchUpHistory(
  gateway: WorkbenchGateway,
  client: QueryClient,
  id: string,
  serverCursor: number,
  signal: AbortSignal,
) {
  const key = queryKeys.sessionDetail(id)
  const after = client.getQueryData<SessionDetail>(key)?.events.at(-1)?.id ?? 0
  let cursor = after
  let refresh = false
  try {
    while (!signal.aborted && cursor < serverCursor) {
      const page = await gateway.getActivityPage(id, cursor)
      if (signal.aborted) break
      if (page === null) {
        await client.invalidateQueries({ queryKey: key })
        break
      }
      const next = page.at(-1)?.id ?? cursor
      if (next <= cursor) break
      cursor = next
      refresh ||= page.some((event) => runTransitions.has(event.kind))
      client.setQueryData<SessionDetail>(
        key,
        (data) =>
          data && {
            ...data,
            events: page.reduce(appendActivity, data.events),
          },
      )
    }
  } finally {
    if (refresh && !signal.aborted) await refreshRuns(gateway, client, id)
  }
  return { after, cursor }
}
