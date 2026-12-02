import { environmentQueries, queryKeys } from '@/application/queries'
import { useXiApi } from '@/application/api-context'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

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
