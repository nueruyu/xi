import { useState } from 'react'
import { useEnvironmentDrafts, type EnvironmentDraft } from './draft'
import { useEnvironments, useSaveEnvironment } from './hooks'

export function useEnvironmentEditor() {
  const query = useEnvironments()
  const save = useSaveEnvironment()
  const { drafts, edit: setDraft, discard, saved: markSaved } = useEnvironmentDrafts()
  const [open, setOpen] = useState(false)
  const [key, setKey] = useState<string | null>(null)
  const [notice, setNotice] = useState('')
  const selected = query.data?.find((env) => env.id === key)
  const draft = (key && drafts[key]) || {
    repositoryPolicy: selected?.repositoryPolicy ?? '',
    name: selected?.name ?? '',
    image: selected?.image ?? 'python:3.11',
    repositories: selected?.repositories.join('\n') ?? '',
    httpsHosts: selected?.httpsHosts.join('\n') ?? '',
  }
  const repositories = draft.repositories
    .split(/\r?\n/)
    .map((repo) => repo.trim())
    .filter(Boolean)
  const policy = draft.repositoryPolicy ?? selected?.repositoryPolicy ?? ''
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
    edit(
      'httpsHosts',
      [
        ...new Set([
          ...(draft.httpsHosts ?? '').split(/\s+/).filter(Boolean),
          'pypi.org',
          'files.pythonhosted.org',
        ]),
      ].join('\n'),
    )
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
        input: {
          repositoryPolicy: policy,
          name: draft.name,
          image: draft.image,
          repositories,
          httpsHosts: (draft.httpsHosts ?? '').split(/\s+/).filter(Boolean),
        },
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
    repositories,
    policy,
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
