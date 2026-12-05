import { useSessionConfigEditor } from './use-session-config-editor'
import { EnvironmentConfigEditor, useConfigEditor } from '@/presentation/environment-config'
import { Button, RetryNotice, Form, Notice, Stack, SettingsSection, Row } from 'coding-agent-ui'

export function SessionConfigEditor({
  sessionId,
  active,
  environment,
  repositories,
}: {
  sessionId: string
  active: boolean
  environment: string
  repositories: readonly string[]
}) {
  const { query, setDraft, canSave, submit, saving, saved, error, text } = useSessionConfigEditor(
    sessionId,
    active,
  )
  const config = useConfigEditor({
    identity: sessionId,
    target: { scope: 'session', sessionId },
    text,
    savedText: query.data?.session ?? '',
    active: active && !!query.data,
    onChange: setDraft,
  })

  return (
    <Stack>
      <SettingsSection title="Environment">
        <p>{environment}</p>
        {repositories.length > 0 && (
          <ul aria-label="Session repositories">
            {repositories.map((repository) => (
              <li key={repository}>
                <code>{repository}</code>
              </li>
            ))}
          </ul>
        )}
      </SettingsSection>
      <SettingsSection title="Environment configuration">
        <Notice tone="muted">Configuration changes take effect on the next run.</Notice>
        {query.isPending && <Notice>Loading settings…</Notice>}
        {query.error && (
          <RetryNotice
            message={query.error.message}
            label="Retry settings"
            retry={() => void query.refetch()}
          />
        )}
        {query.data && (
          <Form
            onSubmit={(event) => {
              event.preventDefault()
              if (config.valid) submit()
            }}
          >
            <EnvironmentConfigEditor
              scope="session"
              repositories={repositories}
              text={text}
              onChange={setDraft}
              inheritedText={query.data.environment}
              editor={config}
              disabled={saving}
            />
            {error && <Notice tone="error">{error}</Notice>}
            <Row>
              <Button type="submit" size="sm" disabled={!canSave || !config.valid}>
                Save changes
              </Button>
              {saved && <Notice>Settings saved.</Notice>}
            </Row>
          </Form>
        )}
      </SettingsSection>
    </Stack>
  )
}
