import { useEffect, useRef } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { Activity, ApprovalDecision, MessageRef, PublicationScope } from '@/domain/run'
import type { SessionListItem } from '@/domain/session'
import { applyMessageText } from './message-text'
import { settleDraft, type InstructionDraft } from './draft'
import { UnconfirmedDelivery, type SessionDetail } from './gateway'
import { useGateway } from './provider'
import { detailKey, listKey, refreshRuns } from './session-cache'

export function useRepositoryPolicy(id: string, open: boolean) {
  const gateway = useGateway()
  const client = useQueryClient()
  const queryKey = ['repository-policy', id] as const
  const query = useQuery({
    queryKey,
    queryFn: () => gateway.getRepositoryPolicy(id),
    enabled: open,
  })
  const save = useMutation({
    mutationFn: (text: string) => gateway.saveRepositoryPolicy(id, text),
    onSuccess: (data) => client.setQueryData(queryKey, data),
  })
  return { query, save }
}

export function useSessions() {
  const gateway = useGateway()
  return useQuery({
    queryKey: listKey,
    queryFn: () => gateway.listSessions(),
    refetchInterval: 3000,
  })
}

export function useCreateSession() {
  const gateway = useGateway()
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ environmentId, title }: { environmentId: string; title: string }) =>
      gateway.createSession(environmentId, title),
    onSuccess: () => client.invalidateQueries({ queryKey: listKey }),
  })
}

export function useRenameSession() {
  const gateway = useGateway()
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ id, title }: { id: string; title: string }) => gateway.renameSession(id, title),
    onSuccess: (session) => {
      client.setQueryData<SessionDetail>(
        detailKey(session.id),
        (current) =>
          current && {
            ...current,
            session: { ...current.session, title: session.title },
          },
      )
      client.setQueryData<readonly SessionListItem[]>(listKey, (current) =>
        current?.map((item) => (item.id === session.id ? { ...item, title: session.title } : item)),
      )
      return client.invalidateQueries({ queryKey: listKey })
    },
  })
}

export function useDeleteSession() {
  const gateway = useGateway()
  const client = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => gateway.deleteSession(id),
    onSuccess: () => client.invalidateQueries({ queryKey: listKey }),
  })
}

export function useSendMessage(id: string) {
  const gateway = useGateway()
  const client = useQueryClient()
  return useMutation({
    mutationFn: (draft: InstructionDraft) =>
      gateway.sendMessage(id, draft.text, draft.submissionId),
    onSuccess: (_, draft) => {
      settleDraft(id, draft.submissionId, 'delivered')
      return refreshRuns(gateway, client, id)
    },
    onError: (error, draft) => {
      if (!(error instanceof UnconfirmedDelivery)) settleDraft(id, draft.submissionId, 'rejected')
    },
  })
}

export function useSendFollowUp(id: string) {
  const gateway = useGateway()
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ runId, draft }: { runId: string; draft: InstructionDraft }) =>
      gateway.sendFollowUp(id, runId, draft.text, draft.submissionId),
    onSuccess: (_, { draft }) => {
      settleDraft(id, draft.submissionId, 'delivered')
      return refreshRuns(gateway, client, id)
    },
    onError: (error, { draft }) => {
      if (!(error instanceof UnconfirmedDelivery)) settleDraft(id, draft.submissionId, 'rejected')
      return refreshRuns(gateway, client, id)
    },
  })
}

export function useCancelQueuedRun(id: string) {
  const gateway = useGateway()
  const client = useQueryClient()
  return useMutation({
    mutationFn: (runId: string) => gateway.cancelQueuedRun(id, runId),
    onSettled: () => refreshRuns(gateway, client, id),
  })
}

export function useStopRun(id: string) {
  const gateway = useGateway()
  const client = useQueryClient()
  return useMutation({
    mutationFn: (runId: string) => gateway.stopRun(id, runId),
    onSettled: () => refreshRuns(gateway, client, id),
  })
}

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

export function usePublicationDiff(sessionId: string, approvalId: string, open: boolean) {
  const gateway = useGateway()
  return useQuery({
    queryKey: ['publication-diff', sessionId, approvalId],
    queryFn: () => gateway.getPublicationDiff(sessionId, approvalId),
    enabled: open,
  })
}

export function usePublicationApprovals(id: string, active: boolean) {
  const gateway = useGateway()
  const client = useQueryClient()
  const queryKey = ['publication-approvals', id] as const
  const query = useQuery({
    queryKey,
    queryFn: () => gateway.getPublicationApprovals(id),
    refetchInterval: ({ state }) => {
      if (active) return 500
      return state.data?.grants.length || state.data?.pending.length ? 3000 : false
    },
  })
  const wasActive = useRef(active)
  useEffect(() => {
    // A different client can grant permission immediately before the run ends.
    if (wasActive.current && !active)
      void client.invalidateQueries({ queryKey: ['publication-approvals', id] })
    wasActive.current = active
  }, [active, id, client])
  const refresh = () => client.invalidateQueries({ queryKey })
  const decide = useMutation({
    mutationFn: ({ approvalId, decision }: { approvalId: string; decision: ApprovalDecision }) =>
      gateway.decidePublication(id, approvalId, decision),
    onSettled: refresh,
  })
  const revoke = useMutation({
    mutationFn: (scope: PublicationScope) => gateway.revokePublication(id, scope),
    onSettled: refresh,
  })
  return { query, decide, revoke }
}
