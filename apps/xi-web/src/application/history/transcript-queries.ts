import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { Activity, MessageRef } from '@/domain/run'
import { historyQueries, queryKeys } from '@/application/queries'
import { useWorkbenchGateway, type SessionDetail } from '@/application/workbench'
import { applyMessageText } from './message-text'

export function useLoadRunTools(id: string, marker: Activity) {
  const gateway = useWorkbenchGateway()
  const client = useQueryClient()
  return useMutation({
    mutationFn: () => client.fetchQuery(historyQueries.tools(gateway, id, marker)),
  })
}

function useMessageText(id: string, ids: readonly MessageRef[], characters: boolean) {
  const gateway = useWorkbenchGateway()
  const client = useQueryClient()
  return useQuery(
    historyQueries.messageText(gateway, id, ids, characters, (values) => {
      client.setQueryData<SessionDetail>(
        queryKeys.sessionDetail(id),
        (data) => data && applyMessageText(data, values, characters),
      )
    }),
  )
}

export function useMessageCharacters(id: string, ids: readonly MessageRef[]) {
  return useMessageText(id, ids, true)
}

export function useMessageBodies(id: string, ids: readonly MessageRef[]) {
  return useMessageText(id, ids, false)
}

export function useSessionEvent(id: string, eventId: number) {
  const gateway = useWorkbenchGateway()
  return useQuery(historyQueries.event(gateway, id, eventId))
}

export function useSessionPatch(id: string, eventId: number) {
  const gateway = useWorkbenchGateway()
  return useQuery(historyQueries.patch(gateway, id, eventId))
}
