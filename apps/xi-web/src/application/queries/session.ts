import type { ApiSchemas, SessionApi } from '@xi/api-client'
import { mutationOptions, queryOptions } from '@tanstack/react-query'
import { toSession } from '@/application/api-mapping'
import type { SessionPolicy } from '@/application/read-models'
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

export const sessionQueries = {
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
