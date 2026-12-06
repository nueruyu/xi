import { useState } from 'react'
import {
  environmentDraft,
  environmentInput,
  useEnvironmentDrafts,
  sameEnvironmentInput,
  validateEnvironment,
  type EnvironmentField,
  type EnvironmentDraft,
} from '@/application/environment'
import { useEnvironments, useSaveEnvironment } from '@/application/queries'

export function useEnvironmentEditor() {
  const query = useEnvironments()
  const save = useSaveEnvironment()
  const { drafts, edit: setDraft, discard, saved: markSaved } = useEnvironmentDrafts()
  const [open, setOpen] = useState(false)
  const [key, setKey] = useState<string | null>(null)
  const [notice, setNotice] = useState('')
  const [touched, setTouched] = useState<Partial<Record<EnvironmentField, boolean>>>({})
  const [advancedOpen, setAdvancedOpen] = useState(false)
  const selected = query.data?.find((env) => env.id === key)
  const draft = (key && drafts[key]) || environmentDraft(selected)
  const input = environmentInput(draft, selected)
  const errors = validateEnvironment(input)
  const changed = !sameEnvironmentInput(
    input,
    environmentInput(environmentDraft(selected), selected),
  )
  const canSave = Boolean(
    key &&
    !save.isPending &&
    !Object.keys(errors).length &&
    (key === 'new' || (selected && changed)),
  )

  function touch(field: EnvironmentField) {
    setTouched((current) => ({ ...current, [field]: true }))
  }

  function show(id: string) {
    setKey(id)
    setOpen(true)
    setNotice('')
    setTouched({})
    setAdvancedOpen(id !== 'new')
    save.reset()
  }
  function changeOpen(next: boolean) {
    if (!save.isPending) setOpen(next)
  }
  function edit(field: keyof EnvironmentDraft, value: string) {
    if (key) setDraft(key, { ...draft, [field]: value })
    if (field !== 'environmentPolicy') touch(field)
  }
  function discardEdits() {
    if (!key) return
    discard(key)
    setTouched({})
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
    changed,
    errors,
    touched,
    touch,
    advancedOpen,
    setAdvancedOpen,
    key,
    draft,
    repositories: input.repositories,
    policy: input.environmentPolicy,
    savedConfig: selected?.environmentPolicy ?? '',
    savedRepositories: selected?.repositories,
    open,
    notice,
    show,
    changeOpen,
    edit,
    discardEdits,
    submit,
    canSave,
    saving: save.isPending,
    saveError: save.error?.message,
  }
}
