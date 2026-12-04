import type { MessageTextPart, SessionSearchEntries } from '@/application/read-models'
import type { SessionExportFile } from '@/application/history'
import type { FullSessionHistory } from '@/application/read-models'
import { skipToken, useQuery, useQueryClient } from '@tanstack/react-query'
import type { MessageRef, ToolHistorySummary } from '@/domain/history'
import { historyQueries } from './history'
import { queryKeys } from './keys'
import { useXiApi } from '@/application/api-context'
import {
  applyMessageText,
  boundConversation,
  type CachedSession,
} from '@/application/session-cache'

export function useRunToolHistory(
  id: string,
  runId: string,
  summary: ToolHistorySummary | undefined,
  open: boolean,
) {
  const api = useXiApi().history
  return useQuery({
    ...(summary
      ? historyQueries.tools(api, id, summary)
      : { queryKey: queryKeys.tools(id, runId, 0), queryFn: skipToken }),
    enabled: open && summary !== undefined,
    retry: false,
    gcTime: 0,
  })
}

export function useChangeIndex(id: string, enabled: boolean) {
  const api = useXiApi().history
  return useQuery(historyQueries.changeIndex(api, id, enabled))
}

function useMessageText(id: string, ids: readonly MessageRef[], part: MessageTextPart) {
  const api = useXiApi().history
  const client = useQueryClient()
  return useQuery(
    historyQueries.messageText(api, id, ids, part, (values) => {
      client.setQueryData<CachedSession>(queryKeys.sessionSnapshot(id), (data) => {
        if (!data) return data
        const hydrated = applyMessageText(data, values, part)
        if (part !== 'body' || !data.conversationPage) return hydrated
        const matchingEvents = new Set(
          data.events.filter((event) => values.has(event.id)).map((event) => event.runId),
        )
        const index = data.runs.findIndex(
          (run) =>
            matchingEvents.has(run.id) ||
            [run, ...run.followUps].some(
              (input) => input.promptRef !== undefined && values.has(input.promptRef),
            ),
        )
        if (index < 0) return hydrated
        const trim = index < data.runs.length / 2 ? 'end' : 'start'
        return boundConversation(hydrated, trim, data.runs[index].id)
      })
      client.setQueryData<SessionSearchEntries>(
        queryKeys.conversationSearch(id),
        (data) => data && applyMessageText(data, values, part),
      )
    }),
  )
}

export function useMessageCharacters(id: string, ids: readonly MessageRef[]) {
  return useMessageText(id, ids, 'characters')
}

export function useMessageBodies(id: string, ids: readonly MessageRef[]) {
  return useMessageText(id, ids, 'body')
}

export function useSessionExportQuery(
  id: string,
  render: (snapshot: FullSessionHistory) => SessionExportFile,
) {
  const history = useXiApi().history
  return useQuery(historyQueries.sessionExport(history, id, render))
}

export function useSessionEvent(id: string, eventId: number) {
  const api = useXiApi().history
  return useQuery(historyQueries.event(api, id, eventId))
}

export function useSessionPatch(id: string, eventId: number) {
  const api = useXiApi().history
  return useQuery(historyQueries.patch(api, id, eventId))
}
