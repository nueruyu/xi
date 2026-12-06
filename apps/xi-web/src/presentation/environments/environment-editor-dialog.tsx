import { defaultEnvironmentImage, environmentNameLimit } from '@/domain/environment'
import { codePointLimitPattern } from '@/lib/text-length'
import { useId, useRef, type RefObject } from 'react'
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
  Disclosure,
  FieldMessage,
  FormBody,
  Input,
  Textarea,
  Field,
  Form,
  Notice,
  Stack,
} from 'coding-agent-ui'

export function EnvironmentEditorDialog({
  editor,
  opener,
}: {
  editor: ReturnType<typeof useEnvironmentEditor>
  opener: RefObject<HTMLButtonElement | null>
}) {
  const { drafts, key, draft, open, edit, saving, errors, touched } = editor
  const name = useRef<HTMLInputElement>(null)
  const fieldId = useId()
  const nameError = touched.name ? errors.name : undefined
  const imageError = touched.image ? errors.image : undefined
  const repositoriesError = touched.repositories ? errors.repositories : undefined
  const config = useConfigEditor({
    identity: key ?? '',
    target: { scope: 'environment', repositories: editor.repositories },
    savedTarget: {
      scope: 'environment',
      repositories: editor.savedRepositories ?? [],
    },
    text: editor.policy,
    savedText: editor.savedConfig,
    active: open,
    validTarget: !errors.repositories,
    onChange: (text) => edit('environmentPolicy', text),
  })
  const busy = saving || config.editing
  const canSave = editor.canSave && config.valid && !busy
  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!busy) editor.changeOpen(next)
      }}
    >
      <DialogContent
        size="workspace"
        scroll="content"
        initialFocus={name}
        finalFocus={opener}
        showCloseButton={false}
      >
        <DialogHeader>
          <DialogTitle>{key === 'new' ? 'New environment' : 'Edit environment'}</DialogTitle>
          <DialogDescription>Changes apply to new sessions.</DialogDescription>
        </DialogHeader>
        <Form
          layout="fixed-footer"
          onSubmit={(event) => {
            event.preventDefault()
            if (canSave) editor.submit()
          }}
        >
          <FormBody>
            <Stack gap="xs">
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
                  aria-invalid={!!nameError}
                  aria-describedby={fieldId + '-name'}
                  onBlur={() => editor.touch('name')}
                  onChange={(event) => edit('name', event.target.value)}
                />
              </Field>
              <FieldMessage id={fieldId + '-name'} error={nameError} />
            </Stack>
            <Stack gap="xs">
              <Field>
                VM image
                <Input
                  name="image"
                  list="vm-image-presets"
                  required
                  value={draft.image}
                  disabled={busy}
                  aria-invalid={!!imageError}
                  aria-describedby={fieldId + '-image'}
                  onBlur={() => editor.touch('image')}
                  onChange={(event) => edit('image', event.target.value)}
                />
              </Field>
              <FieldMessage id={fieldId + '-image'} error={imageError} />
            </Stack>
            <datalist id="vm-image-presets">
              <option value={defaultEnvironmentImage}>Python 3.11 + Node.js 24</option>
              <option value="python:3.11">Python 3.11</option>
            </datalist>
            <Stack gap="xs">
              <Field>
                GitHub repositories
                <Textarea
                  name="repositories"
                  rows={3}
                  required
                  value={draft.repositories}
                  disabled={busy}
                  aria-invalid={!!repositoriesError}
                  aria-describedby={fieldId + '-repositories'}
                  onBlur={() => editor.touch('repositories')}
                  onChange={(event) => edit('repositories', event.target.value)}
                  placeholder={'owner/repository\nowner/another-repository'}
                />
              </Field>
              <FieldMessage id={fieldId + '-repositories'} error={repositoriesError} />
            </Stack>
            <Disclosure
              key={key}
              variant="settings"
              summary={<strong>Access settings</strong>}
              open={editor.advancedOpen}
              onToggle={(event) => editor.setAdvancedOpen(event.currentTarget.open)}
            >
              <EnvironmentConfigEditor
                key={key}
                scope="environment"
                repositories={editor.repositories}
                text={editor.policy}
                onChange={(value) => edit('environmentPolicy', value)}
                editor={config}
                disabled={saving}
              />
            </Disclosure>
            {!editor.advancedOpen && config.error && (
              <Notice tone="error">Access settings: {config.error}</Notice>
            )}
            {editor.saveError && <Notice tone="error">{editor.saveError}</Notice>}
          </FormBody>
          <DialogFooter
            leading={
              key &&
              drafts[key] &&
              editor.changed && (
                <Button type="button" variant="ghost" disabled={busy} onClick={editor.discardEdits}>
                  Discard edits
                </Button>
              )
            }
          >
            <DialogClose render={<Button type="button" variant="outline" disabled={busy} />}>
              Close
            </DialogClose>
            <Button type="submit" disabled={!canSave}>
              {saving ? 'Saving…' : key === 'new' ? 'Create environment' : 'Save changes'}
            </Button>
          </DialogFooter>
        </Form>
      </DialogContent>
    </Dialog>
  )
}
