import { useState } from 'react'
import { useManagedTargets } from '@/application/publication'
import type { ManagedTarget } from '@/domain/publication'
import {
  Button,
  Input,
  Notice,
  SettingRow,
  SettingsGroup,
  SettingsSection,
  Disclosure,
} from 'coding-agent-ui'

function AddTarget({
  repository,
  kind,
  busy,
  onAdd,
}: {
  repository: string
  kind: 'branch' | 'pull request'
  busy: boolean
  onAdd: (target: ManagedTarget) => Promise<void>
}) {
  const [value, setValue] = useState('')
  const text = value.trim()
  const number = Number(text)
  const valid = kind === 'branch' ? Boolean(text) : Number.isSafeInteger(number) && number > 0
  function add() {
    if (!valid || busy) return
    const target = kind === 'branch' ? { repository, branch: text } : { repository, number }
    void onAdd(target).then(
      () => setValue(''),
      () => {},
    )
  }
  return (
    <SettingRow
      label={
        <Input
          aria-label={repository + ' ' + kind}
          value={value}
          placeholder={kind === 'branch' ? 'Branch name' : 'PR number'}
          disabled={busy}
          onChange={(event) => setValue(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Enter') {
              event.preventDefault()
              add()
            }
          }}
        />
      }
    >
      <Button type="button" size="sm" variant="outline" disabled={!valid || busy} onClick={add}>
        Add {kind}
      </Button>
    </SettingRow>
  )
}

export function ManagedRepositoryTargets({
  sessionId,
  repositories,
}: {
  sessionId: string
  repositories: readonly string[]
}) {
  const { targets, loading, busy, error, setManaged } = useManagedTargets(sessionId)
  return (
    <SettingsSection title="Managed repository targets">
      <Notice tone="muted">
        Management changes apply immediately. Operation permissions still apply.
      </Notice>
      {loading && <Notice>Loading managed targets…</Notice>}
      {repositories.map((repository) => (
        <Disclosure key={repository} variant="settings" summary={repository} open>
          <SettingsGroup>
            {targets
              .filter((target) => target.repository === repository)
              .map((target) => (
                <SettingRow
                  key={JSON.stringify(target)}
                  label={target.branch ?? 'PR #' + target.number}
                >
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={busy}
                    onClick={() => void setManaged({ ...target, managed: false }).catch(() => {})}
                  >
                    Remove
                  </Button>
                </SettingRow>
              ))}
            {(['branch', 'pull request'] as const).map((kind) => (
              <AddTarget
                key={kind}
                repository={repository}
                kind={kind}
                busy={busy || loading}
                onAdd={(target) => setManaged({ ...target, managed: true })}
              />
            ))}
          </SettingsGroup>
        </Disclosure>
      ))}
      {error && <Notice tone="error">{error}</Notice>}
    </SettingsSection>
  )
}
