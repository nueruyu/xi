import { Boxes, Plus } from 'lucide-react'
import { useState } from 'react'
import { useEnvironments, useSaveEnvironment } from '@/application/environment'
import type { Environment } from '@/domain/environment'
import { Button } from '@/presentation/ui/button'

interface Draft {
  name: string
  image: string
  repositories: string
}

function initialDraft(environment?: Environment): Draft {
  return {
    name: environment?.name ?? '',
    image: environment?.image ?? 'python:3.11',
    repositories: environment?.repositories.join('\n') ?? '',
  }
}

export function EnvironmentPage() {
  const query = useEnvironments()
  const save = useSaveEnvironment()
  const [selection, setSelection] = useState<string | null>(null)
  const [drafts, setDrafts] = useState<Record<string, Draft>>({})
  const [notice, setNotice] = useState('')
  const selected = query.data?.find((env) => env.id === selection)
  const key = selection ?? 'new'
  const draft = drafts[key] ?? initialDraft(selected)

  function discard(target: string) {
    setDrafts((current) => Object.fromEntries(Object.entries(current).filter(([id]) => id !== target)))
  }

  function select(id: string | null) {
    setSelection(id)
    setNotice('')
    save.reset()
  }

  function edit(field: keyof Draft, value: string) {
    setDrafts((current) => ({ ...current, [key]: { ...draft, [field]: value } }))
    setNotice('')
  }

  return <section className="settings-page">
    <div className="eyebrow"><Boxes size={15} /> CONFIGURATION</div>
    <h1>Environments</h1>
    <p className="quiet">Reuse a VM image and a set of GitHub repositories across sessions.</p>
    <div className="environments-layout">
      <div className="env-list">
        <Button variant="outline" aria-pressed={selection === null} disabled={save.isPending} onClick={() => select(null)}>
          <Plus size={16} /> New environment{drafts.new && ' · Draft'}
        </Button>
        {query.isLoading && <p role="status">Loading environments…</p>}
        {query.error && <>
          <p role="alert">{query.error.message}</p>
          <Button size="sm" variant="outline" onClick={() => void query.refetch()}>Retry loading environments</Button>
        </>}
        {query.data?.map((env) => <button key={env.id} type="button"
          className={env.id === selection ? 'selected' : ''} aria-pressed={env.id === selection}
          disabled={save.isPending} onClick={() => select(env.id)}>
          <strong>{env.name}</strong><span>{env.repositories.length} repositories{drafts[env.id] && ' · Unsaved edits'}</span>
        </button>)}
      </div>
      <form className="env-form panel" onSubmit={(event) => {
        event.preventDefault()
        save.mutate({ id: selected?.id, input: {
          name: draft.name,
          image: draft.image,
          repositories: draft.repositories.split(/\r?\n/).map((repo) => repo.trim()).filter(Boolean),
        } }, { onSuccess: (saved) => {
          discard(key)
          setSelection(saved.id)
          setNotice(`Saved ${saved.name}.`)
        } })
      }}>
        <h2>{selected ? 'Edit environment' : 'New environment'}</h2>
        <label>Environment name<input name="name" required maxLength={100} value={draft.name}
          disabled={save.isPending} onChange={(event) => edit('name', event.target.value)} /></label>
        <label>VM image<input name="image" required value={draft.image} disabled={save.isPending}
          onChange={(event) => edit('image', event.target.value)} /></label>
        <label>GitHub repositories<textarea name="repositories" rows={5} required value={draft.repositories}
          disabled={save.isPending} onChange={(event) => edit('repositories', event.target.value)}
          placeholder={'owner/repository\nowner/another-repository'} /></label>
        <p className="quiet">One repository per line. Changes apply to new sessions only.</p>
        {save.error && <p role="alert">{save.error.message}</p>}
        {notice && <p role="status">{notice}</p>}
        <div className="environment-actions">
          <Button type="submit" disabled={save.isPending}>{save.isPending ? 'Saving…' : 'Save environment'}</Button>
          {drafts[key] && <Button type="button" variant="outline" disabled={save.isPending} onClick={() => {
            discard(key)
            save.reset()
          }}>Discard edits</Button>}
        </div>
      </form>
    </div>
  </section>
}
