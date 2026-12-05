import { defaultEnvironmentImage, environmentNameLimit } from '@/domain/environment'
import { codePointLimitPattern } from '@/lib/text-length'
import { useRef, type RefObject } from 'react'
import type { useEnvironmentEditor } from './use-environment-editor'
import { EnvironmentConfigEditor, useConfigEditor } from '@/presentation/environment-config'
import {
  Button,
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  Input,
  Textarea,
  Field,
  Form,
  Notice,
} from 'coding-agent-ui'

export function EnvironmentEditorDialog({
  editor,
  opener,
}: {
  editor: ReturnType<typeof useEnvironmentEditor>
  opener: RefObject<HTMLButtonElement | null>
}) {
  const { drafts, key, draft, open, edit, saving } = editor
  const name = useRef<HTMLInputElement>(null)
  const config = useConfigEditor({
    identity: key ?? '',
    target: { scope: 'environment', repositories: editor.repositories },
    savedTarget: { scope: 'environment', repositories: editor.savedRepositories ?? editor.repositories },
    text: editor.policy,
    savedText: editor.savedConfig,
    active: open,
    onChange: (text) => edit('environmentPolicy', text),
  })
  const busy = saving || config.editing
  return (
    <Dialog open={open} onOpenChange={(next) => { if (!busy) editor.changeOpen(next) }}>
      <DialogContent size="workspace" initialFocus={name} finalFocus={opener} showCloseButton={false}>
        <DialogHeader>
          <DialogTitle>{key === 'new' ? 'New environment' : 'Edit environment'}</DialogTitle>
          <DialogDescription>Changes apply to new sessions.</DialogDescription>
        </DialogHeader>
        <Form
          onSubmit={(event) => {
            event.preventDefault()
            if (config.valid && !config.editing) editor.submit()
          }}
        >
          <Field>
            Environment name
            <Input
              ref={name}
              name="name"
              required
              pattern={codePointLimitPattern(environmentNameLimit)}
              title={`Use up to ${environmentNameLimit} characters.`}
              value={draft.name}
              disabled={busy}
              onChange={(event) => edit('name', event.target.value)}
            />
          </Field>
          <Field>
            VM image
            <Input
              name="image"
              list="vm-image-presets"
              required
              value={draft.image}
              disabled={busy}
              onChange={(event) => edit('image', event.target.value)}
            />
          </Field>
          <datalist id="vm-image-presets">
            <option value={defaultEnvironmentImage}>Python 3.11 + Node.js 24</option>
            <option value="python:3.11">Python 3.11</option>
          </datalist>
          <Field>
            GitHub repositories
            <Textarea
              name="repositories"
              rows={3}
              required
              value={draft.repositories}
              disabled={busy}
              onChange={(event) => edit('repositories', event.target.value)}
              placeholder={'owner/repository\nowner/another-repository'}
            />
          </Field>
          <EnvironmentConfigEditor
            key={key}
            scope="environment"
            repositories={editor.repositories}
            text={editor.policy}
            onChange={(value) => edit('environmentPolicy', value)}
            editor={config}
            disabled={saving}
          />
          {editor.saveError && <Notice tone="error">{editor.saveError}</Notice>}
          <DialogFooter
            leading={
              key &&
              drafts[key] && (
                <Button
                  type="button"
                  variant="ghost"
                  disabled={busy}
                  onClick={editor.discardEdits}
                >
                  Discard edits
                </Button>
              )
            }
          >
            <DialogClose render={<Button type="button" variant="outline" disabled={busy} />}>
              Close
            </DialogClose>
            <Button type="submit" disabled={!editor.canSave || !config.valid || busy}>
              {saving ? 'Saving…' : key === 'new' ? 'Create environment' : 'Save changes'}
            </Button>
          </DialogFooter>
        </Form>
      </DialogContent>
    </Dialog>
  )
}
