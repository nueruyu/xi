import {
  recentRunCount,
  type ConversationPageInfo,
  type ConversationRequest,
  type SessionSearchEntries,
} from '@/application/read-models'
import type { MessageMatch } from '@/application/conversation-search'
import type { Run } from '@/domain/run'
import { runRangeBounds, type RunRange } from './run-range'

export type SearchFocusTarget = Pick<MessageMatch, 'target' | 'query'>

export type ConversationDestination =
  | { kind: 'earlier'; startRunId: string; focusRunId?: string }
  | { kind: 'later'; endBeforeRunId: string | null }
  | { kind: 'match'; range: RunRange; focus: SearchFocusTarget }

export type ConversationNavigationPlan =
  | { destination: ConversationDestination; requiredRunIds: readonly string[] }
  | {
      page: ConversationRequest
      focus?: SearchFocusTarget
      focusAddedRun?: boolean
      matchText?: SessionSearchEntries
    }

const contextRunsBeforeMatch = 3

export function getNavigationBounds(
  runs: readonly Run[],
  range: RunRange,
  page?: ConversationPageInfo,
) {
  const { start, end } = page ? { start: 0, end: runs.length } : runRangeBounds(runs, range)
  const earlier = page ? page.firstRunNumber - 1 : start
  const later = page ? Math.max(0, page.totalRuns - earlier - runs.length) : runs.length - end
  return { start, end, earlier, later }
}

type NavigationBounds = ReturnType<typeof getNavigationBounds>

export function planEarlierNavigation(
  runs: readonly Run[],
  { start, earlier }: NavigationBounds,
  paged: boolean,
  focusAddedRun: boolean,
): ConversationNavigationPlan | undefined {
  if (!earlier) return
  if (paged) {
    if (runs[0]) return { page: { direction: 'before', anchor: runs[0].id }, focusAddedRun }
    return
  }
  const first = Math.max(0, start - recentRunCount)
  return {
    destination: {
      kind: 'earlier',
      startRunId: runs[first].id,
      focusRunId: focusAddedRun ? runs[start - 1].id : undefined,
    },
    requiredRunIds: runs.slice(first, start).map((run) => run.id),
  }
}

export function planLaterNavigation(
  runs: readonly Run[],
  { end, later }: NavigationBounds,
  paged: boolean,
): ConversationNavigationPlan | undefined {
  if (!later) return
  if (paged) {
    const last = runs.at(-1)
    if (last) return { page: { direction: 'after', anchor: last.id } }
    return
  }
  const nextEnd = end + recentRunCount
  return {
    destination: { kind: 'later', endBeforeRunId: runs[nextEnd]?.id ?? null },
    requiredRunIds: runs.slice(end, nextEnd).map((run) => run.id),
  }
}

type MatchNavigationPlan =
  | { kind: 'focus'; focus: SearchFocusTarget; matchText?: SessionSearchEntries }
  | { kind: 'navigate'; request: ConversationNavigationPlan }

export function planMatchNavigation(
  runs: readonly Run[],
  paged: boolean,
  { target, query }: SearchFocusTarget,
  entries?: SessionSearchEntries,
): MatchNavigationPlan | undefined {
  const focus = { target, query }
  if (paged) {
    const matchText = entries && {
      runs: entries.runs.filter((run) => run.id === target.runId),
      events:
        target.kind === 'event'
          ? entries.events.filter((event) => event.id === target.eventId)
          : [],
    }
    if (runs.some((run) => run.id === target.runId)) return { kind: 'focus', focus, matchText }
    return {
      kind: 'navigate',
      request: { page: { direction: 'at', anchor: target.runId }, focus, matchText },
    }
  }
  const index = runs.findIndex((run) => run.id === target.runId)
  if (index < 0) return
  const first = Math.max(0, index - contextRunsBeforeMatch)
  const end = first + recentRunCount
  return {
    kind: 'navigate',
    request: {
      destination: {
        kind: 'match',
        range: { pinnedStartRunId: runs[first].id, endBeforeRunId: runs[end]?.id ?? null },
        focus,
      },
      requiredRunIds: runs.slice(first, end).map((run) => run.id),
    },
  }
}
