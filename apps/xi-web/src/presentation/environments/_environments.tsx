import { Boxes, Plus } from 'lucide-react'
import { useState } from 'react'
import { useEnvironments, useSaveEnvironment } from '@/application/environments'
import type { Environment } from '@/domain/environment'
import { Button } from '@/presentation/ui/button'

function EnvironmentForm({ selected, onSaved }: { selected: Environment | undefined; onSaved: () => void }) {
  const save = useSaveEnvironment()
  return <form className="env-form panel" onSubmit={(event) => {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    save.mutate({ id: selected?.id, input: {
      name: String(fields.get('name')), image: String(fields.get('image')),
      repositories: String(fields.get('repositories')).split(/\r?\n/).map((repo) => repo.trim()).filter(Boolean),
    } }, { onSuccess: onSaved })
  }}>
    <h2>{selected ? 'Edit environment' : 'New environment'}</h2>
    <label>Environment name<input name="name" required maxLength={100} defaultValue={selected?.name} /></label>
    <label>VM image<input name="image" required defaultValue={selected?.image ?? 'python:3.11'} /></label>
    <label>GitHub repositories<textarea name="repositories" rows={5} required
      defaultValue={selected?.repositories.join('\n')} placeholder={'owner/repository\nowner/another-repository'} /></label>
    <p className="quiet">One repository per line. All repositories are prepared when a new session first runs.</p>
    {save.error && <p role="alert">{save.error.message}</p>}
    <Button type="submit" disabled={save.isPending}>{save.isPending ? 'Saving…' : 'Save environment'}</Button>
  </form>
}

export function EnvironmentPage() {
  const query = useEnvironments()
  const [selection, setSelection] = useState<string | null>(null)
  const selected = query.data?.find((env) => env.id === selection)
  return <section className="settings-page">
    <div className="eyebrow"><Boxes size={15} /> CONFIGURATION</div>
    <h1>Environments</h1>
    <p className="quiet">Reuse a VM image and a set of GitHub repositories across sessions.</p>
    <div className="environments-layout">
      <div className="env-list">
        <Button variant="outline" onClick={() => setSelection(null)}><Plus size={16} /> New environment</Button>
        {query.isLoading && <p>Loading environments…</p>}
        {query.error && <p role="alert">{query.error.message}</p>}
        {query.data?.map((env) => <button key={env.id} type="button" className={env.id === selection ? 'selected' : ''}
          onClick={() => setSelection(env.id)}>
          <strong>{env.name}</strong><span>{env.repositories.length} repositories</span>
        </button>)}
      </div>
      <EnvironmentForm key={selection ?? 'new'} selected={selected} onSaved={() => setSelection(null)} />
    </div>
  </section>
}
