import { queryOptions } from '@tanstack/react-query'
import { queryKeys } from './keys'
import type { SessionGateway } from '@/application/ports'

const sessionListPollMs = 3000

export const sessionQueries = {
  list: (gateway: SessionGateway) =>
    queryOptions({
      queryKey: queryKeys.sessions,
      queryFn: () => gateway.listSessions(),
      refetchInterval: sessionListPollMs,
    }),
  policy: (gateway: SessionGateway, id: string) =>
    queryOptions({
      queryKey: queryKeys.policy(id),
      queryFn: () => gateway.getRepositoryPolicy(id),
    }),
}
