import { environmentQueries, queryKeys } from '@/application/queries'
import { useEnvironmentGateway } from '@/application/gateway-context'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { EnvironmentInput } from '@/application/ports'

export function useEnvironments() {
  const gateway = useEnvironmentGateway()
  return useQuery(environmentQueries.list(gateway))
}

export function useSaveEnvironment() {
  const gateway = useEnvironmentGateway()
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ input, id }: { input: EnvironmentInput; id?: string }) =>
      gateway.saveEnvironment(input, id),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.environments }),
  })
}
