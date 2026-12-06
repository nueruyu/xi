import { useSessionConfigQuery } from '@/application/queries'
import { useState } from 'react'

export function useSessionConfigEditor(sessionId: string, active: boolean) {
  const [draft, setDraft] = useState<string>()
  const { query, save } = useSessionConfigQuery(sessionId, active)

  const text = draft ?? query.data?.session ?? ''
  const changed = query.data !== undefined && text !== query.data.session
  const canSave = changed && !save.isPending

  function submit() {
    if (canSave) {
      save.mutate(text, { onSuccess: () => setDraft(undefined) })
    }
  }
  return {
    query,
    setDraft,
    canSave,
    changed,
    submit,
    saving: save.isPending,
    saved: save.isSuccess && draft === undefined,
    error: save.error?.message,
    text,
  }
}
