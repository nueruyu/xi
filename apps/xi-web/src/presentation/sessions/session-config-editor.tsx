import { useSessionConfigEditor } from '@/application/environment-config'
import { EnvironmentConfigEditor } from '@/presentation/environment-config'
import { ManagedRepositoryTargets } from './managed-repository-targets'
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
  const {
    inheritedText,
    loading,
    loadError,
    reload,
    config,
    setDraft,
    canSave,
    submit,
    saving,
    saved,
    error,
    text,
  } = useSessionConfigEditor(sessionId, active)

  return (
    <Form
      layout="fixed-footer"
      onSubmit={(event) => {
        event.preventDefault()
        if (canSave) submit()
      }}
    >
      <FormBody>
        <SettingsSection title="Configuration">
          <Notice tone="muted">Configuration changes take effect on the next run.</Notice>
          {loading && <Notice>Loading settings…</Notice>}
          {loadError && <RetryNotice message={loadError} label="Retry settings" retry={reload} />}
          {inheritedText !== undefined && (
            <EnvironmentConfigEditor
              scope="session"
              repositories={repositories}
              text={text}
              onChange={setDraft}
              inheritedText={inheritedText}
              environmentName={environment}
              editor={config}
              disabled={saving}
            />
          )}
          {error && <Notice tone="error">{error}</Notice>}
        </SettingsSection>
        <ManagedRepositoryTargets sessionId={sessionId} repositories={repositories} />
      </FormBody>
      <FormFooter leading={saved && <Notice>Settings saved.</Notice>}>
        <Button type="submit" size="sm" disabled={!canSave}>
          {saving ? 'Saving…' : 'Save changes'}
        </Button>
      </FormFooter>
    </Form>
  )
}
