import type { ApiSchemas, EnvironmentApi } from '@xi/api-client'
import {
  mutationOptions,
  queryOptions,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query'
import { useXiApi } from '@/application/api-context'
import type { EnvironmentInput } from '@/application/environment'
import type { Environment } from '@/domain/environment'
import { queryKeys } from './keys'

function toEnvironment(dto: ApiSchemas['EnvironmentPayload']): Environment {
  return {
    environmentPolicy: dto.environment_policy ?? '',
    id: dto.id,
    name: dto.name,
    image: dto.image,
    repositories: dto.repositories,
    httpsHosts: dto.https_hosts,
  }
}

const environmentQueries = {
  list: (api: EnvironmentApi) =>
    queryOptions({
      queryKey: queryKeys.environments,
      queryFn: async () => (await api.listEnvironments()).environments.map(toEnvironment),
    }),
  save: (api: EnvironmentApi) =>
    mutationOptions({
      mutationFn: async ({ input, id }: { input: EnvironmentInput; id?: string }) => {
        const body = {
          name: input.name,
          image: input.image,
          repositories: input.repositories,
          environment_policy: input.environmentPolicy,
        }
        const result = id
          ? await api.updateEnvironment(id, body)
          : await api.createEnvironment(body)
        return toEnvironment(result.environment)
      },
    }),
}

export function useEnvironments() {
  const api = useXiApi().environments
  return useQuery(environmentQueries.list(api))
}

export function useSaveEnvironment() {
  const api = useXiApi().environments
  const client = useQueryClient()
  return useMutation({
    ...environmentQueries.save(api),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.environments }),
  })
}
