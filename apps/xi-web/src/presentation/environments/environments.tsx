import { environmentNameLimit } from '@/domain/environment'
import { codePointLimitPattern } from '@/lib/text-length'
import { Boxes, ChevronRight, Plus } from 'lucide-react'
import { useRef } from 'react'
import { useEnvironmentEditor } from '@/application/environment'
import { RepositoryPolicyInput } from '@/presentation/repository-policy'
import {
  Button,
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  RetryNotice,
} from 'coding-agent-ui'

export function EnvironmentPage() {
  const editor = useEnvironmentEditor()
  const { query, drafts, key, draft, open, notice, edit, saving } = editor
  const opener = useRef<HTMLButtonElement>(null)
  const name = useRef<HTMLInputElement>(null)

  function show(id: string, trigger: HTMLButtonElement) {
    opener.current = trigger
    editor.show(id)
  }

  return (
    <section className="settings-page">
      <header className="environment-header">
        <div>
          <h1>Environments</h1>
          <p className="quiet">VM images and repositories for your sessions.</p>
        </div>
        <Button aria-haspopup="dialog" onClick={(event) => show('new', event.currentTarget)}>
          <Plus /> New environment{drafts.new && ' · Draft'}
        </Button>
      </header>
      {query.isLoading && <p role="status">Loading environments…</p>}
      {query.error && (
        <RetryNotice
          message={query.error.message}
          label="Retry loading environments"
          retry={() => void query.refetch()}
        />
      )}
      {query.isSuccess && !query.data.length && <p className="quiet">No environments yet.</p>}
      <div className="environment-list">
        {query.data?.map((env) => (
          <button
            key={env.id}
            type="button"
            aria-haspopup="dialog"
            onClick={(event) => show(env.id, event.currentTarget)}
          >
            <Boxes aria-hidden="true" size={19} />
            <span>
              <strong>{env.name}</strong>
              <small>
                {env.repositories.length}{' '}
                {env.repositories.length === 1 ? 'repository' : 'repositories'}
                {drafts[env.id] && ' · Unsaved edits'}
              </small>
            </span>
            <code>{env.image}</code>
            <ChevronRight aria-hidden="true" size={15} />
          </button>
        ))}
      </div>
      {notice && <p role="status">{notice}</p>}
      <Dialog open={open} onOpenChange={editor.changeOpen}>
        <DialogContent
          className="workbench-dialog environment-dialog"
          initialFocus={name}
          finalFocus={opener}
          showCloseButton={false}
        >
          <DialogHeader>
            <DialogTitle>{key === 'new' ? 'New environment' : 'Edit environment'}</DialogTitle>
            <DialogDescription>Changes apply to new sessions.</DialogDescription>
          </DialogHeader>
          <form
            className="dialog-form"
            onSubmit={(event) => {
              event.preventDefault()
              editor.submit()
            }}
          >
            <label>
              Environment name
              <input
                ref={name}
                name="name"
                required
                pattern={codePointLimitPattern(environmentNameLimit)}
                title={`Use up to ${environmentNameLimit} characters.`}
                value={draft.name}
                disabled={saving}
                onChange={(event) => edit('name', event.target.value)}
              />
            </label>
            <label>
              VM image
              <input
                name="image"
                required
                value={draft.image}
                disabled={saving}
                onChange={(event) => edit('image', event.target.value)}
              />
            </label>
            <label>
              GitHub repositories
              <textarea
                name="repositories"
                rows={3}
                required
                value={draft.repositories}
                disabled={saving}
                onChange={(event) => edit('repositories', event.target.value)}
                placeholder={'owner/repository\nowner/another-repository'}
              />
            </label>
            <label>
              Allowed HTTPS hosts
              <textarea
                name="httpsHosts"
                rows={2}
                value={draft.httpsHosts ?? ''}
                disabled={saving}
                placeholder="One hostname per line"
                onChange={(event) => edit('httpsHosts', event.target.value)}
              />
            </label>
            <div className="network-setting">
              <Button
                size="sm"
                type="button"
                variant="outline"
                disabled={saving}
                onClick={editor.addPyPIHosts}
              >
                Add PyPI hosts
              </Button>
              <p className="quiet">
                Leave empty for an offline VM. PyPI enables Python package downloads.
              </p>
            </div>
            <RepositoryPolicyInput
              label="Repository policy (TOML)"
              repositories={editor.repositories}
              value={editor.policy}
              disabled={saving}
              onChange={(value) => edit('repositoryPolicy', value)}
            />
            {editor.saveError && <p role="alert">{editor.saveError}</p>}
            <DialogFooter>
              {key && drafts[key] && (
                <Button
                  type="button"
                  variant="ghost"
                  className="discard-draft"
                  disabled={saving}
                  onClick={editor.discardEdits}
                >
                  Discard edits
                </Button>
              )}
              <DialogClose render={<Button type="button" variant="outline" disabled={saving} />}>
                Close
              </DialogClose>
              <Button type="submit" disabled={!editor.canSave}>
                {saving ? 'Saving…' : key === 'new' ? 'Create environment' : 'Save changes'}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </section>
  )
}
