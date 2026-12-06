import { Plus } from 'lucide-react'
import { useRef } from 'react'
import { Button, SettingsPage, ResourceList, Notice, RetryNotice } from 'coding-agent-ui'
import { useEnvironmentEditor } from './use-environment-editor'
import { EnvironmentEditorDialog } from './environment-editor-dialog'
import { EnvironmentListItem } from './environment-list-item'

export function EnvironmentPage() {
  const editor = useEnvironmentEditor()
  const { catalog, notice } = editor
  const opener = useRef<HTMLButtonElement>(null)

  function show(id: string, trigger: HTMLButtonElement) {
    opener.current = trigger
    editor.show(id)
  }

  return (
    <SettingsPage
      title="Environments"
      description="VM images and repositories for your sessions."
      actions={
        <Button aria-haspopup="dialog" onClick={(event) => show('new', event.currentTarget)}>
          <Plus /> New environment
        </Button>
      }
    >
      {catalog.loading && <Notice>Loading environments…</Notice>}
      {catalog.error && (
        <RetryNotice
          message={catalog.error}
          label="Retry loading environments"
          retry={catalog.reload}
        />
      )}
      {catalog.loaded && !catalog.items.length && (
        <Notice tone="muted">No environments yet.</Notice>
      )}
      <ResourceList>
        {catalog.items.map((env) => (
          <EnvironmentListItem key={env.id} env={env} onOpen={(trigger) => show(env.id, trigger)} />
        ))}
      </ResourceList>
      {notice && <Notice>{notice}</Notice>}
      <EnvironmentEditorDialog editor={editor} opener={opener} />
    </SettingsPage>
  )
}
