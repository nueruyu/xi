import { Plus } from 'lucide-react'
import { useRef } from 'react'
import { Button, SettingsPage, ResourceList, Notice, RetryNotice } from 'coding-agent-ui'
import { useEnvironmentEditor } from './use-environment-editor'
import { EnvironmentEditorDialog } from './environment-editor-dialog'
import { EnvironmentListItem } from './environment-list-item'

export function EnvironmentPage() {
  const editor = useEnvironmentEditor()
  const { query, drafts, notice } = editor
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
          <Plus /> New environment{drafts.new && ' · Draft'}
        </Button>
      }
    >
      {query.isLoading && <Notice>Loading environments…</Notice>}
      {query.error && (
        <RetryNotice
          message={query.error.message}
          label="Retry loading environments"
          retry={() => void query.refetch()}
        />
      )}
      {query.isSuccess && !query.data.length && <Notice tone="muted">No environments yet.</Notice>}
      <ResourceList>
        {query.data?.map((env) => (
          <EnvironmentListItem
            key={env.id}
            env={env}
            hasDraft={Boolean(drafts[env.id])}
            onOpen={(trigger) => show(env.id, trigger)}
          />
        ))}
      </ResourceList>
      {notice && <Notice>{notice}</Notice>}
      <EnvironmentEditorDialog editor={editor} opener={opener} />
    </SettingsPage>
  )
}
