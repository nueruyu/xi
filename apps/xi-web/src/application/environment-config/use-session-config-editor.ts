import { useSessionConfigQuery } from '@/application/queries'
import { useConfigEditor } from './use-config-editor'
import { useState } from 'react'

export function useSessionConfigEditor(sessionId: string, active: boolean) {
  const [draft, setDraft] = useState<string>()
  const { query, save } = useSessionConfigQuery(sessionId, active)

  const text = draft ?? query.data?.session ?? ''
  const config = useConfigEditor({
    identity: sessionId,
    target: { scope: 'session', sessionId },
    text,
    savedText: query.data?.session ?? '',
    active: active && !!query.data,
    onChange: setDraft,
  })
  const changed = query.data !== undefined && config.changed
  const canSave = changed && config.valid && !save.isPending

  function submit() {
    if (canSave) {
      save.mutate(text, { onSuccess: () => setDraft(undefined) })
    }
  }
  return {
    inheritedText: query.data?.environment,
    loading: query.isPending,
    loadError: query.error?.message,
    reload: () => void query.refetch(),
    config,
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
