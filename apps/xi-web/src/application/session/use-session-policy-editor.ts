import { queryKeys, sessionQueries } from '@/application/queries'
import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useXiApi } from '@/application/api-context'

export function useSessionPolicyEditor(sessionId: string, active: boolean) {
  const [draft, setDraft] = useState<string>()
  const api = useXiApi().sessions
  const client = useQueryClient()
  const queryKey = queryKeys.policy(sessionId)
  const query = useQuery({ ...sessionQueries.policy(api, sessionId), enabled: active })
  const save = useMutation({
    ...sessionQueries.savePolicy(api, sessionId),
    onSuccess: (data) => {
      client.setQueryData(queryKey, data)
      setDraft(undefined)
    },
  })
  function submit() {
    if (draft !== undefined && !save.isPending) save.mutate(draft)
  }
  return {
    query,
    setDraft,
    canSave: draft !== undefined && !save.isPending,
    submit,
    saving: save.isPending,
    saved: save.isSuccess && draft === undefined,
    error: save.error?.message,
    text: draft ?? query.data?.session ?? '',
  }
}
