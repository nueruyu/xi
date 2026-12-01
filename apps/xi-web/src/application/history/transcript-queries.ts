import type { MessageTextPart, SessionSearchEntries } from '@/application/ports'
import { exportSession } from './export-session'
import { loadToolHistory } from './load-tool-history'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { MessageRef, ToolHistorySummary } from '@/domain/history'
import { historyQueries, queryKeys } from '@/application/queries'
import { useSessionHistoryGateway } from '@/application/gateway-context'
import { applyMessageText, type CachedSession } from '@/application/session-cache'

export function useLoadRunTools(id: string, summary: ToolHistorySummary) {
  const gateway = useSessionHistoryGateway()
  const client = useQueryClient()
  return useMutation({
    mutationFn: () =>
      client.fetchQuery(
        historyQueries.tools(id, summary, () =>
          loadToolHistory(summary, (after) =>
            gateway.getToolPage(id, summary.runId, after, summary.throughEventId),
          ),
        ),
      ),
  })
}

function useMessageText(id: string, ids: readonly MessageRef[], part: MessageTextPart) {
  const gateway = useSessionHistoryGateway()
  const client = useQueryClient()
  return useQuery(
    historyQueries.messageText(gateway, id, ids, part, (values) => {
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
  const history = useSessionHistoryGateway()
  return useQuery(historyQueries.sessionExport(id, () => exportSession(history, id)))
}

export function useSessionEvent(id: string, eventId: number) {
  const gateway = useSessionHistoryGateway()
  return useQuery(historyQueries.event(gateway, id, eventId))
}

export function useSessionPatch(id: string, eventId: number) {
  const gateway = useSessionHistoryGateway()
  return useQuery(historyQueries.patch(gateway, id, eventId))
}
