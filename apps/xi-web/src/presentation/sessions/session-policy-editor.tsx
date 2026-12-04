import { useSessionPolicyEditor } from './use-session-policy-editor'
import { EnvironmentPolicyInput } from '@/presentation/environment-policy'
import { Button, RetryNotice } from 'coding-agent-ui'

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
    <div className="session-settings">
      <section className="session-environment">
        <h2>Environment</h2>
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
      </section>
      <section className="session-environment">
        <h2>Environment policy</h2>
        <p className="quiet">Policy changes take effect on the next run.</p>
        {query.isPending && <p role="status">Loading settings…</p>}
        {query.error && (
          <RetryNotice
            message={query.error.message}
            label="Retry settings"
            retry={() => void query.refetch()}
          />
        )}
        {query.data && (
          <form
            className="dialog-form"
            onSubmit={(event) => {
              event.preventDefault()
              submit()
            }}
          >
            <label>
              Environment at session creation
              <textarea
                rows={4}
                readOnly
                value={query.data.environment}
                placeholder="Using xi defaults"
              />
            </label>
            <EnvironmentPolicyInput
              label="Session overrides (TOML)"
              repositories={repositories}
              value={text}
              inheritedHosts={query.data.inheritedHosts}
              inheritedPolicy={query.data.environment}
              disabled={saving}
              onChange={setDraft}
            />
            {error && <p role="alert">{error}</p>}
            <div className="session-settings-actions">
              <Button type="submit" size="sm" disabled={!canSave}>
                Save changes
              </Button>
              {saved && <p role="status">Settings saved.</p>}
            </div>
          </form>
        )}
      </section>
    </div>
  )
}
