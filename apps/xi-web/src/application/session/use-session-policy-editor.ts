import { useSessionPolicyQuery } from '@/application/queries'
import { useState } from 'react'

export function useSessionPolicyEditor(sessionId: string) {
  const [open, setOpen] = useState(false)
  const [draft, setDraft] = useState<string>()
  const { query, save } = useSessionPolicyQuery(sessionId, open)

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
