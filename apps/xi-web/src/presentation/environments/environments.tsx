import { Boxes, ChevronRight, Plus } from 'lucide-react'
import { useRef, useState, type FormEvent } from 'react'
import { useEnvironments, useSaveEnvironment } from '@/application/environment'
import { Button } from '@/presentation/ui/button'
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/presentation/ui/dialog'
import { useEnvironmentDrafts, type EnvironmentDraft } from './environment-drafts'

export function EnvironmentPage() {
  const query = useEnvironments()
  const save = useSaveEnvironment()
  const { drafts, edit: setDraft, discard, saved: markSaved } = useEnvironmentDrafts()
  const [open, setOpen] = useState(false)
  const [key, setKey] = useState<string | null>(null)
  const [notice, setNotice] = useState('')
  const opener = useRef<HTMLButtonElement>(null)
  const name = useRef<HTMLInputElement>(null)
  const selected = query.data?.find(env => env.id === key)
  const draft = (key && drafts[key]) || {
    repositoryPolicy: selected?.repositoryPolicy ?? '',
    name: selected?.name ?? '', image: selected?.image ?? 'python:3.11',
    repositories: selected?.repositories.join('\n') ?? '', httpsHosts: selected?.httpsHosts.join('\n') ?? '',
  }

  function show(id: string, trigger: HTMLButtonElement) {
    opener.current = trigger
    setKey(id)
    setOpen(true)
    setNotice('')
    save.reset()
  }

  function edit(field: keyof EnvironmentDraft, value: string) {
    if (key) setDraft(key, { ...draft, [field]: value })
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    if (!key || save.isPending || (key !== 'new' && !selected)) return
    void save.mutateAsync({ id: selected?.id, input: {
      repositoryPolicy: draft.repositoryPolicy ?? selected?.repositoryPolicy ?? '',
      name: draft.name, image: draft.image,
      repositories: draft.repositories.split(/\r?\n/).map(repo => repo.trim()).filter(Boolean),
      httpsHosts: (draft.httpsHosts ?? '').split(/\s+/).filter(Boolean),
    } }).then(saved => {
      markSaved(key, drafts[key])
      setOpen(false)
      setNotice('Saved ' + saved.name + '.')
    }).catch(() => { /* The form displays the mutation error. */ })
  }

  return <section className="settings-page">
    <header className="environment-header"><div><h1>Environments</h1>
      <p className="quiet">VM images and repositories for your sessions.</p></div>
      <Button aria-haspopup="dialog" onClick={event => show('new', event.currentTarget)}>
        <Plus /> New environment{drafts.new && ' · Draft'}
      </Button>
    </header>
    {query.isLoading && <p role="status">Loading environments…</p>}
    {query.error && <div><p role="alert">{query.error.message}</p>
      <Button size="sm" variant="outline" onClick={() => void query.refetch()}>Retry loading environments</Button></div>}
    {query.isSuccess && !query.data.length && <p className="quiet">No environments yet.</p>}
    <div className="environment-list">
      {query.data?.map(env => <button key={env.id} type="button" aria-haspopup="dialog" onClick={event => show(env.id, event.currentTarget)}>
        <Boxes aria-hidden="true" size={19} /><span><strong>{env.name}</strong>
        <small>{env.repositories.length} {env.repositories.length === 1 ? 'repository' : 'repositories'}{drafts[env.id] && ' · Unsaved edits'}</small></span>
        <code>{env.image}</code><ChevronRight aria-hidden="true" size={15} />
      </button>)}
    </div>
    {notice && <p role="status">{notice}</p>}
    <Dialog open={open} onOpenChange={next => { if (!save.isPending) setOpen(next) }}>
      <DialogContent className="workbench-dialog environment-dialog" initialFocus={name} finalFocus={opener} showCloseButton={false}>
        <DialogHeader><DialogTitle>{key === 'new' ? 'New environment' : 'Edit environment'}</DialogTitle>
          <DialogDescription>Changes apply to new sessions.</DialogDescription></DialogHeader>
        <form className="dialog-form" onSubmit={submit}>
          <label>Environment name<input ref={name} name="name" required pattern="[\s\S]{0,100}" title="Use up to 100 characters." value={draft.name}
            disabled={save.isPending} onChange={event => edit('name', event.target.value)} /></label>
          <label>VM image<input name="image" required value={draft.image} disabled={save.isPending}
            onChange={event => edit('image', event.target.value)} /></label>
          <label>GitHub repositories<textarea name="repositories" rows={3} required value={draft.repositories}
            disabled={save.isPending} onChange={event => edit('repositories', event.target.value)}
            placeholder={'owner/repository\nowner/another-repository'} /></label>
          <label>Allowed HTTPS hosts<textarea name="httpsHosts" rows={2} value={draft.httpsHosts ?? ''} disabled={save.isPending}
            placeholder="One hostname per line" onChange={event => edit('httpsHosts', event.target.value)} /></label>
          <div className="network-setting"><Button size="sm" type="button" variant="outline" disabled={save.isPending}
            onClick={() => edit('httpsHosts', [...new Set([...(draft.httpsHosts ?? '').split(/\s+/).filter(Boolean), 'pypi.org', 'files.pythonhosted.org'])].join('\n'))}>Add PyPI hosts</Button>
            <p className="quiet">Leave empty for an offline VM. PyPI enables Python package downloads.</p></div>
          <label>Repository policy (TOML)<textarea rows={5} spellCheck={false}
            placeholder={'[repositories."owner/repo"]\nread = "allow"\npush.session_branch = "ask"\ncreate_pull_request = "ask"'}
            disabled={save.isPending} value={draft.repositoryPolicy ?? selected?.repositoryPolicy ?? ''}
            onChange={event => edit('repositoryPolicy', event.target.value)} /></label>
          {save.error && <p role="alert">{save.error.message}</p>}
          <DialogFooter>
            {key && drafts[key] && <Button type="button" variant="ghost" className="discard-draft" disabled={save.isPending} onClick={() => {
              discard(key)
              save.reset()
            }}>Discard edits</Button>}
            <DialogClose render={<Button type="button" variant="outline" disabled={save.isPending} />}>Close</DialogClose>
            <Button type="submit" disabled={save.isPending || !key || (key !== 'new' && !selected)}>
              {save.isPending ? 'Saving…' : key === 'new' ? 'Create environment' : 'Save changes'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  </section>
}
