import type { EnvironmentConfigApi } from '@xi/api-client'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useXiApi } from '@/application/api-context'
import type { ConfigEdit, ConfigTarget } from '@/application/environment-config'
import { queryKeys } from './keys'

const previewCacheMs = 30_000

function preview(
  api: EnvironmentConfigApi,
  target: ConfigTarget,
  text: string,
  edits?: ConfigEdit[],
) {
  const body = { text, edits }
  return target.scope === 'environment'
    ? api.previewEnvironmentConfig({ ...body, repositories: [...target.repositories] })
    : api.previewSessionConfig(target.sessionId, body)
}

export function useConfigPreview(target: ConfigTarget, text: string, enabled: boolean) {
  const api = useXiApi().environmentConfig
  return useQuery({
    queryKey: queryKeys.configPreview(target, text),
    queryFn: () => preview(api, target, text),
    enabled,
    retry: false,
    staleTime: previewCacheMs,
    gcTime: previewCacheMs,
  })
}

export function useEditConfig() {
  const api = useXiApi().environmentConfig
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({
      target,
      text,
      edits,
    }: {
      target: ConfigTarget
      text: string
      edits: ConfigEdit[]
    }) => preview(api, target, text, edits),
    onSuccess: (result, { target }) =>
      client.setQueryData(queryKeys.configPreview(target, result.text), result),
  })
}

export function useSessionConfigQuery(id: string, enabled: boolean) {
  const api = useXiApi().environmentConfig
  const client = useQueryClient()
  const queryKey = queryKeys.config(id)
  const query = useQuery({
    queryKey,
    queryFn: () => api.getSessionConfig(id),
    enabled,
  })
  const save = useMutation({
    mutationFn: (text: string) => api.saveSessionConfig(id, { session: text }),
    onSuccess: (result) => client.setQueryData(queryKey, result),
  })
  return { query, save }
}
