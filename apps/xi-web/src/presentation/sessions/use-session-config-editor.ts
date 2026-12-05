import { useSessionConfigQuery } from '@/application/queries'
import { useState } from 'react'

export function useSessionConfigEditor(sessionId: string, active: boolean) {
  const [draft, setDraft] = useState<string>()
  const { query, save } = useSessionConfigQuery(sessionId, active)

  function submit() {
    if (draft !== undefined && !save.isPending) {
      save.mutate(draft, { onSuccess: () => setDraft(undefined) })
    }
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
