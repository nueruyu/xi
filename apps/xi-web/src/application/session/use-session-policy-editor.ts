import { queryKeys, sessionQueries } from '@/application/queries'
import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useXiApi } from '@/application/api-context'

export function useSessionPolicyEditor(sessionId: string) {
  const [open, setOpen] = useState(false)
  const [draft, setDraft] = useState<string>()
  const { query, save } = useSessionPolicy(sessionId, open)

  function changeOpen(next: boolean) {
    if (save.isPending) return
    setOpen(next)
    if (!next) {
      setDraft(undefined)
      save.reset()
    }
  }
  const canSave = draft !== undefined && !save.isPending
  function submit() {
    if (!canSave) return
    save.mutate(draft, {
      onSuccess: () => {
        setDraft(undefined)
        setOpen(false)
      },
    })
  }
  return {
    open,
    changeOpen,
    query,
    setDraft,
    canSave,
    submit,
    saving: save.isPending,
    error: save.error?.message,
    text: draft ?? query.data?.session ?? '',
  }
}

function useSessionPolicy(id: string, open: boolean) {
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
