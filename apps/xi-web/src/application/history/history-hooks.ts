import type { MessageTextPart, SessionSearchEntries } from '@/application/read-models'
import { exportSession } from './export-session'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { MessageRef, ToolHistorySummary } from '@/domain/history'
import { historyQueries, queryKeys } from '@/application/queries'
import { useXiApi } from '@/application/api-context'
import { applyMessageText, type CachedSession } from '@/application/session-cache'

export function useLoadRunTools(id: string, summary: ToolHistorySummary) {
  const api = useXiApi().history
  const client = useQueryClient()
  return useMutation({
    mutationFn: () => client.fetchQuery(historyQueries.tools(api, id, summary)),
  })
}

function useMessageText(id: string, ids: readonly MessageRef[], part: MessageTextPart) {
  const api = useXiApi().history
  const client = useQueryClient()
  return useQuery(
    historyQueries.messageText(api, id, ids, part, (values) => {
      client.setQueryData<CachedSession>(
        queryKeys.sessionSnapshot(id),
        (data) => data && applyMessageText(data, values, part),
      )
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

export function useSessionExport(id: string) {
  const history = useXiApi().history
  return useQuery(historyQueries.sessionExport(history, id, exportSession))
}

export function useSessionEvent(id: string, eventId: number) {
  const api = useXiApi().history
  return useQuery(historyQueries.event(api, id, eventId))
}

export function useSessionPatch(id: string, eventId: number) {
  const api = useXiApi().history
  return useQuery(historyQueries.patch(api, id, eventId))
}
