import type {
  ConversationPageInfo,
  ConversationRequest,
  SessionSearchEntries,
} from '@/application/read-models'
import type { MessageMatch } from '@/application/conversation-search'
import type { Run } from '@/domain/run'

export type SearchFocusTarget = Pick<MessageMatch, 'target' | 'query'>

export interface ConversationNavigationPlan {
  page: ConversationRequest
  focus?: SearchFocusTarget
  focusAddedRun?: boolean
  matchText?: SessionSearchEntries
}

export function getNavigationBounds(runs: readonly Run[], page?: ConversationPageInfo) {
  const earlier = page ? page.firstRunNumber - 1 : 0
  const later = page ? Math.max(0, page.totalRuns - earlier - runs.length) : 0
  return { earlier, later }
}

type NavigationBounds = ReturnType<typeof getNavigationBounds>

export function planEarlierNavigation(
  runs: readonly Run[],
  { earlier }: NavigationBounds,
  focusAddedRun: boolean,
): ConversationNavigationPlan | undefined {
  if (earlier && runs[0])
    return { page: { direction: 'before', anchor: runs[0].id }, focusAddedRun }
}

export function planLaterNavigation(
  runs: readonly Run[],
  { later }: NavigationBounds,
): ConversationNavigationPlan | undefined {
  const last = runs.at(-1)
  if (later && last) return { page: { direction: 'after', anchor: last.id } }
}

type MatchNavigationPlan =
  | { kind: 'focus'; focus: SearchFocusTarget; matchText?: SessionSearchEntries }
  | { kind: 'navigate'; request: ConversationNavigationPlan }

export function planMatchNavigation(
  runs: readonly Run[],
  { target, query }: SearchFocusTarget,
  entries?: SessionSearchEntries,
): MatchNavigationPlan {
  const focus = { target, query }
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
