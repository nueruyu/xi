import { Boxes, Plus } from 'lucide-react'
import { useState } from 'react'
import { useEnvironments, useSaveEnvironment } from '@/application/environment'
import type { Environment } from '@/domain/environment'
import { Button } from '@/presentation/ui/button'
import { useEnvironmentDrafts, type EnvironmentDraft } from './environment-drafts'

function initialDraft(environment?: Environment): EnvironmentDraft {
  return {
    httpsHosts: environment?.httpsHosts.join('\n') ?? '',
    name: environment?.name ?? '',
    image: environment?.image ?? 'python:3.11',
    repositories: environment?.repositories.join('\n') ?? '',
  }
}

export function EnvironmentPage() {
  const query = useEnvironments()
  const save = useSaveEnvironment()
  const { selection, drafts, select: setSelection, edit: setDraft, discard, saved: markSaved } = useEnvironmentDrafts()
  const [notice, setNotice] = useState('')
  const selected = query.data?.find((env) => env.id === selection)
  const key = selection ?? 'new'
  const draft = drafts[key] ?? initialDraft(selected)

  function select(id: string | null) {
    setSelection(id)
    setNotice('')
    save.reset()
  }

  function edit(field: keyof EnvironmentDraft, value: string) {
    setDraft(key, { ...draft, [field]: value })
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
        if (save.isPending || (selection !== null && !selected)) return
        void save.mutateAsync({ id: selected?.id, input: {
          httpsHosts: (draft.httpsHosts ?? '').split(/\s+/).filter(Boolean),
          name: draft.name,
          image: draft.image,
          repositories: draft.repositories.split(/\r?\n/).map((repo) => repo.trim()).filter(Boolean),
        } }).then((saved) => {
          markSaved(key, drafts[key], saved)
          setNotice(`Saved ${saved.name}.`)
        }).catch(() => { /* The save error stays visible below. */ })
      }}>
        <h2>{selected ? 'Edit environment' : 'New environment'}</h2>
        <label>Environment name<input name="name" required maxLength={100} value={draft.name}
          disabled={save.isPending} onChange={(event) => edit('name', event.target.value)} /></label>
        <label>VM image<input name="image" required value={draft.image} disabled={save.isPending}
          onChange={(event) => edit('image', event.target.value)} /></label>
        <label>GitHub repositories<textarea name="repositories" rows={5} required value={draft.repositories}
          disabled={save.isPending} onChange={(event) => edit('repositories', event.target.value)}
          placeholder={'owner/repository\nowner/another-repository'} /></label>
        <label>Allowed HTTPS hosts<textarea name="httpsHosts" rows={2} value={draft.httpsHosts ?? ''} disabled={save.isPending}
          placeholder="One hostname per line" onChange={(event) => edit('httpsHosts', event.target.value)} /></label>
        <div className="network-setting"><Button size="sm" type="button" variant="outline" disabled={save.isPending}
          onClick={() => edit('httpsHosts', [...new Set([...(draft.httpsHosts ?? '').split(/\s+/).filter(Boolean), 'pypi.org', 'files.pythonhosted.org'])].join('\n'))}>Add PyPI hosts</Button>
          <p className="quiet">Leave empty for an offline VM. PyPI enables Python package downloads.</p></div>
        <p className="quiet">One repository per line. Changes apply to new sessions only.</p>
        {save.error && <p role="alert">{save.error.message}</p>}
        {notice && <p role="status">{notice}</p>}
        <div className="environment-actions">
          <Button type="submit" disabled={save.isPending || (selection !== null && !selected)}>{save.isPending ? 'Saving…' : 'Save environment'}</Button>
          {drafts[key] && <Button type="button" variant="outline" disabled={save.isPending} onClick={() => {
            discard(key)
            save.reset()
          }}>Discard edits</Button>}
        </div>
      </form>
    </div>
  </section>
}
