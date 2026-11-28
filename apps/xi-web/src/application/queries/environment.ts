import { queryOptions } from '@tanstack/react-query'
import { queryKeys } from './keys'
import type { EnvironmentGateway } from '@/application/ports'

export const environmentQueries = {
  list: (gateway: EnvironmentGateway) =>
    queryOptions({
      queryKey: queryKeys.environments,
      queryFn: () => gateway.listEnvironments(),
    }),
}
