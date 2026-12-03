import type { ApiSchemas, SessionApi } from '@xi/api-client'
import {
  mutationOptions,
  queryOptions,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query'
import { useXiApi } from '@/application/api-context'
import { toSession } from '@/application/api-mapping'
import type { SessionPolicy } from '@/application/read-models'
import type { CachedSession } from '@/application/session-cache'
import type { SessionListItem } from '@/domain/session'
import { queryKeys } from './keys'

const sessionListPollMs = 3000

function toPolicy(dto: ApiSchemas['SessionPolicyDTO']): SessionPolicy {
  return {
    environment: dto.environment,
    session: dto.session,
    inheritedHosts: dto.inherited_https_hosts,
  }
}

const sessionQueries = {
  list: (api: SessionApi) =>
    queryOptions({
      queryKey: queryKeys.sessions,
      queryFn: async (): Promise<readonly SessionListItem[]> => {
        const { sessions } = await api.listSessions()
        return sessions.map((item) => ({
          ...toSession(item),
          workState: item.work_state ?? null,
          queuedRuns: item.queued_runs ?? 0,
          lastEventId: item.last_event_id,
        }))
      },
      refetchInterval: sessionListPollMs,
    }),
  policy: (api: SessionApi, id: string) =>
    queryOptions({
      queryKey: queryKeys.policy(id),
      queryFn: async () => toPolicy(await api.getSessionPolicy(id)),
    }),
  savePolicy: (api: SessionApi, id: string) =>
    mutationOptions({
      mutationFn: async (text: string) =>
        toPolicy(await api.saveSessionPolicy(id, { session: text })),
    }),
  create: (api: SessionApi) =>
    mutationOptions({
      mutationFn: async ({ environmentId, title }: { environmentId: string; title: string }) => {
        const { session } = await api.createSession({ environment_id: environmentId, title })
        return toSession(session)
      },
    }),
  rename: (api: SessionApi) =>
    mutationOptions({
      mutationFn: async ({ id, title }: { id: string; title: string }) =>
        toSession(await api.renameSession(id, { title })),
    }),
  delete: (api: SessionApi) =>
    mutationOptions({ mutationFn: (id: string) => api.deleteSession(id) }),
}

export function useSessions() {
  const api = useXiApi().sessions
  return useQuery(sessionQueries.list(api))
}

export function useCreateSession() {
  const api = useXiApi().sessions
  const client = useQueryClient()
  return useMutation({
    ...sessionQueries.create(api),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.sessions }),
  })
}

export function useRenameSession() {
  const api = useXiApi().sessions
  const client = useQueryClient()
  return useMutation({
    ...sessionQueries.rename(api),
    onSuccess: (session) => {
      client.setQueryData<CachedSession>(
        queryKeys.sessionSnapshot(session.id),
        (current) =>
          current && {
            ...current,
            session: { ...current.session, title: session.title },
          },
      )
      client.setQueryData<readonly SessionListItem[]>(queryKeys.sessions, (current) =>
        current?.map((item) => (item.id === session.id ? { ...item, title: session.title } : item)),
      )
      return client.invalidateQueries({ queryKey: queryKeys.sessions })
    },
  })
}

export function useDeleteSession() {
  const api = useXiApi().sessions
  const client = useQueryClient()
  return useMutation({
    ...sessionQueries.delete(api),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.sessions }),
  })
}

export function useSessionPolicyQuery(id: string, open: boolean) {
  const api = useXiApi().sessions
  const client = useQueryClient()
  const queryKey = queryKeys.policy(id)
  const query = useQuery({ ...sessionQueries.policy(api, id), enabled: open })
  const save = useMutation({
    ...sessionQueries.savePolicy(api, id),
    onSuccess: (data) => client.setQueryData(queryKey, data),
  })
  return { query, save }
}

export function useCachedSessionSummary(id: string) {
  const api = useXiApi().sessions
  // The frame already refreshes the lightweight session list.
  return useQuery({
    ...sessionQueries.list(api),
    enabled: false,
    select: (sessions) => sessions.find((item) => item.id === id),
  })
}
