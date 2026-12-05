import { useSessionPolicyEditor } from './use-session-policy-editor'
import { EnvironmentPolicyInput } from '@/presentation/environment-policy'
import {
  Button,
  RetryNotice,
  Textarea,
  Field,
  Form,
  Notice,
  SettingsSections,
  SettingsSection,
  Row,
} from 'coding-agent-ui'

export function SessionPolicyEditor({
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
  const { query, setDraft, canSave, submit, saving, saved, error, text } = useSessionPolicyEditor(
    sessionId,
    active,
  )

  return (
    <SettingsSections>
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
      <SettingsSection title="Environment policy">
        <Notice tone="muted">Policy changes take effect on the next run.</Notice>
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
              submit()
            }}
          >
            <Field>
              Environment at session creation
              <Textarea
                rows={4}
                readOnly
                value={query.data.environment}
                placeholder="Using xi defaults"
              />
            </Field>
            <EnvironmentPolicyInput
              label="Session overrides (TOML)"
              repositories={repositories}
              value={text}
              inheritedHosts={query.data.inheritedHosts}
              inheritedPolicy={query.data.environment}
              disabled={saving}
              onChange={setDraft}
            />
            {error && <Notice tone="error">{error}</Notice>}
            <Row>
              <Button type="submit" size="sm" disabled={!canSave}>
                Save changes
              </Button>
              {saved && <Notice>Settings saved.</Notice>}
            </Row>
          </Form>
        )}
      </SettingsSection>
    </SettingsSections>
  )
}
