import { queryKeys, sessionQueries } from '@/application/queries'
import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useSessionGateway } from '@/application/gateway-context'

export function useSessionPolicyEditor(sessionId: string) {
  const [open, setOpen] = useState(false)
  const [draft, setDraft] = useState<string>()
  const { query, save } = useRepositoryPolicy(sessionId, open)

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

function useRepositoryPolicy(id: string, open: boolean) {
  const gateway = useSessionGateway()
  const client = useQueryClient()
  const queryKey = queryKeys.policy(id)
  const query = useQuery({ ...sessionQueries.policy(gateway, id), enabled: open })
  const save = useMutation({
    mutationFn: (text: string) => gateway.saveRepositoryPolicy(id, text),
    onSuccess: (data) => client.setQueryData(queryKey, data),
  })
  return { query, save }
}
