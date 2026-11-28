import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { Activity, MessageRef } from '@/domain/run'
import type { SessionDetail } from './gateway'
import { applyMessageText } from './message-text'
import { useGateway } from './provider'
import { detailKey } from './session-cache'

export function useLoadRunTools(id: string, marker: Activity) {
  const gateway = useGateway()
  const client = useQueryClient()
  return useMutation({
    mutationFn: () =>
      client.fetchQuery({
        queryKey: ['run-tools', id, marker.runId, marker.id],
        staleTime: Infinity,
        queryFn: async () => {
          const events: Activity[] = []
          let cursor = 0
          while (cursor < marker.id) {
            const page = await gateway.getToolPage(id, marker.runId, cursor, marker.id)
            const next = page.at(-1)?.id ?? cursor
            if (next <= cursor || next > marker.id) throw new Error('Incomplete tool activity.')
            events.push(...page)
            cursor = next
          }
          if (events.length !== Number(marker.text))
            throw new Error('Tool activity changed. Refresh the session.')
          return events
        },
      }),
  })
}

function useMessageText(id: string, ids: readonly MessageRef[], characters: boolean) {
  const gateway = useGateway()
  const client = useQueryClient()
  return useQuery({
    queryKey: [characters ? 'message-characters' : 'message-bodies', id, ids],
    enabled: ids.length > 0,
    queryFn: async () => {
      const values = characters
        ? await gateway.getMessageCharacters(id, ids)
        : await gateway.getMessageBodies(id, ids)
      if (
        !ids.every(
          (key) => typeof values.get(key) === 'string' || (characters && values.get(key) === null),
        )
      ) {
        throw new Error('Incomplete message history.')
      }
      client.setQueryData<SessionDetail>(
        detailKey(id),
        (data) => data && applyMessageText(data, values, characters),
      )
      return ids.length
    },
  })
}

export function useMessageCharacters(id: string, ids: readonly MessageRef[]) {
  return useMessageText(id, ids, true)
}

export function useMessageBodies(id: string, ids: readonly MessageRef[]) {
  return useMessageText(id, ids, false)
}

export function useSessionEvent(id: string, eventId: number) {
  const gateway = useGateway()
  return useQuery({
    queryKey: ['session-event', id, eventId],
    queryFn: () => gateway.getEvent(id, eventId),
    staleTime: Infinity,
  })
}

export function useSessionPatch(id: string, eventId: number) {
  const gateway = useGateway()
  return useQuery({
    queryKey: ['session-patch', id, eventId],
    queryFn: () => gateway.getPatch(id, eventId),
    staleTime: Infinity,
  })
}
