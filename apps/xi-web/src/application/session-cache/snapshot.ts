import type { SessionSnapshot } from '@/application/ports'
import type { Run, SessionUsage } from '@/domain/run'
import { appendActivity, isAssistantMessage, retainLoadedTools } from '@/domain/history'
import { retainInstructionText } from './message-text'

export type CachedSession = SessionSnapshot & { runsCursor?: number }

export function mergeRunPage(
  current: CachedSession | undefined,
  page: { runs: readonly Run[]; partial: boolean; cursor: number; sessionUsage?: SessionUsage },
) {
  const { runs, partial, cursor } = page
  if (!current || (current.runsCursor ?? 0) > cursor) return current
  if (!partial) return { ...current, runs, runsCursor: cursor, sessionUsage: page.sessionUsage }
  const remaining = new Map(runs.map((run) => [run.id, run]))
  const updated = current.runs.map((run) => {
    const changed = remaining.get(run.id)
    remaining.delete(run.id)
    return changed ?? run
  })
  return {
    ...current,
    runs: [...updated, ...remaining.values()],
    runsCursor: cursor,
    sessionUsage: page.sessionUsage,
  }
}

export function reconcileSnapshot(
  snapshot: SessionSnapshot,
  current?: CachedSession,
): CachedSession {
  const cursor = snapshot.events.at(-1)?.id ?? 0
  if (!current) return { ...snapshot, runsCursor: cursor }
  const events = snapshot.events.slice()
  if (events.some((event) => event.textDeferred)) {
    const loaded = new Map(
      current.events
        .filter(
          (e) => (!e.textDeferred || e.searchCharacters !== undefined) && isAssistantMessage(e),
        )
        .map((e) => [e.id, e]),
    )
    for (let i = 0; i < events.length; i++) {
      if (events[i].textDeferred) events[i] = loaded.get(events[i].id) ?? events[i]
    }
  }
  const pending = current.events.filter((event) => event.id > cursor)
  const newerRuns = current.runsCursor !== undefined && current.runsCursor > cursor
  return {
    ...snapshot,
    runs: newerRuns ? current.runs : retainInstructionText(snapshot.runs, current.runs),
    sessionUsage: newerRuns ? current.sessionUsage : snapshot.sessionUsage,
    runsCursor: newerRuns ? current.runsCursor : cursor,
    events: pending.reduce(appendActivity, retainLoadedTools(events, current.events)),
  }
}
