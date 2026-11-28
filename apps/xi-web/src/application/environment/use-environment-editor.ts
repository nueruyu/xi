import { useState } from 'react'
import { useEnvironmentDrafts } from './draft'
import {
  environmentDraft,
  environmentInput,
  withPyPIHosts,
  type EnvironmentDraft,
} from './environment-form'
import { useEnvironments, useSaveEnvironment } from './hooks'

export function useEnvironmentEditor() {
  const query = useEnvironments()
  const save = useSaveEnvironment()
  const { drafts, edit: setDraft, discard, saved: markSaved } = useEnvironmentDrafts()
  const [open, setOpen] = useState(false)
  const [key, setKey] = useState<string | null>(null)
  const [notice, setNotice] = useState('')
  const selected = query.data?.find((env) => env.id === key)
  const draft = (key && drafts[key]) || environmentDraft(selected)
  const input = environmentInput(draft, selected)
  const canSave = Boolean(key && !save.isPending && (key === 'new' || selected))

  function show(id: string) {
    setKey(id)
    setOpen(true)
    setNotice('')
    save.reset()
  }
  function changeOpen(next: boolean) {
    if (!save.isPending) setOpen(next)
  }
  function edit(field: keyof EnvironmentDraft, value: string) {
    if (key) setDraft(key, { ...draft, [field]: value })
  }
  function addPyPIHosts() {
    edit('httpsHosts', withPyPIHosts(draft.httpsHosts))
  }
  function discardEdits() {
    if (!key) return
    discard(key)
    save.reset()
  }
  function submit() {
    if (!canSave || !key) return
    void save
      .mutateAsync({
        id: selected?.id,
        input,
      })
      .then((saved) => {
        markSaved(key, drafts[key])
        setOpen(false)
        setNotice('Saved ' + saved.name + '.')
      })
      .catch(() => {
        /* The form shows the mutation error. */
      })
  }
  return {
    query,
    drafts,
    key,
    draft,
    repositories: input.repositories,
    policy: input.repositoryPolicy,
    open,
    notice,
    show,
    changeOpen,
    edit,
    addPyPIHosts,
    discardEdits,
    submit,
    canSave,
    saving: save.isPending,
    saveError: save.error?.message,
  }
}
