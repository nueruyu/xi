import { useSessionConfigEditor } from './use-session-config-editor'
import { EnvironmentConfigEditor, useConfigEditor } from '@/presentation/environment-config'
import {
  Button,
  RetryNotice,
  Form,
  FormBody,
  FormFooter,
  Notice,
  SettingsSection,
} from 'coding-agent-ui'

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
    <Form
      layout="fixed-footer"
      onSubmit={(event) => {
        event.preventDefault()
        if (canSave && config.valid) submit()
      }}
    >
      <FormBody>
        <SettingsSection title="Configuration">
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
            <EnvironmentConfigEditor
              scope="session"
              repositories={repositories}
              text={text}
              onChange={setDraft}
              inheritedText={query.data.environment}
              environmentName={environment}
              editor={config}
              disabled={saving}
            />
          )}
          {error && <Notice tone="error">{error}</Notice>}
        </SettingsSection>
      </FormBody>
      <FormFooter leading={saved && <Notice>Settings saved.</Notice>}>
        <Button type="submit" size="sm" disabled={!canSave || !config.valid}>
          {saving ? 'Saving…' : 'Save changes'}
        </Button>
      </FormFooter>
    </Form>
  )
}
