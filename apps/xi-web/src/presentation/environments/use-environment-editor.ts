import { useState } from 'react'
import {
  environmentDraft,
  environmentInput,
  useEnvironmentDrafts,
  sameEnvironmentFields,
  validateEnvironment,
  type EnvironmentField,
  type EnvironmentDraft,
} from '@/application/environment'
import { useEnvironments, useSaveEnvironment } from '@/application/queries'
import { useConfigEditor } from '@/presentation/environment-config'

export function useEnvironmentEditor() {
  const query = useEnvironments()
  const save = useSaveEnvironment()
  const { drafts, edit: setDraft, saved: markSaved } = useEnvironmentDrafts()
  const [open, setOpen] = useState(false)
  const [key, setKey] = useState<string | null>(null)
  const [notice, setNotice] = useState('')
  const [touched, setTouched] = useState<Partial<Record<EnvironmentField, boolean>>>({})
  const [advancedOpen, setAdvancedOpen] = useState(false)
  const selected = query.data?.find((env) => env.id === key)
  const draft = (key && drafts[key]) || environmentDraft(selected)
  const input = environmentInput(draft, selected)
  const errors = validateEnvironment(input)
  const config = useConfigEditor({
    identity: key ?? '',
    target: { scope: 'environment', repositories: input.repositories },
    savedTarget: { scope: 'environment', repositories: selected?.repositories ?? [] },
    text: input.environmentPolicy,
    savedText: selected?.environmentPolicy ?? '',
    active: open,
    // Repository membership is required to save an environment, but not to preview defaults.
    validTarget: input.repositories.length === 0 || !errors.repositories,
    onChange: (text) => edit('environmentPolicy', text),
  })
  const changed =
    !sameEnvironmentFields(input, environmentInput(environmentDraft(selected), selected)) ||
    config.changed
  const canSave = Boolean(
    key &&
    !save.isPending &&
    !Object.keys(errors).length &&
    config.valid &&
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
    config,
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
    submit,
    canSave,
    saving: save.isPending,
    saveError: save.error?.message,
  }
}
