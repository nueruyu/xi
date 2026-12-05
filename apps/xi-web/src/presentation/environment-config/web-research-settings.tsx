import { useState } from 'react'
import { Button, Field, Notice, Row, SettingsSection, Stack, Textarea } from 'coding-agent-ui'
import { ConfigChoice } from './config-choice'
import {
  hostList,
  removeConfig,
  researchLabel,
  setConfig,
  sourceLabels,
  type ConfigSettingsProps,
} from './config-fields'

type Mode = 'inherit' | 'public' | 'allowlist' | 'disabled'

export function WebResearchSettings({ scope, resolution, disabled, apply }: ConfigSettingsProps) {
  const [draft, setDraft] = useState<string>()
  const research = resolution.web_research
  const policy = research[scope]
  const parent = scope === 'session' ? (research.environment ?? research.default) : research.default
  const mode: Mode = draft !== undefined ? 'allowlist' : (policy?.mode ?? 'inherit')
  const options: { value: Mode; label: string }[] = [
    { value: 'inherit', label: 'Inherit (' + researchLabel(parent) + ')' },
    { value: 'public', label: 'Public HTTPS' },
    { value: 'allowlist', label: 'Allowlist' },
    { value: 'disabled', label: 'Disabled' },
  ]

  function changeMode(value: Mode) {
    if (value === 'allowlist') {
      setDraft((policy?.allowed_hosts ?? parent.allowed_hosts).join('\n'))
      return
    }
    setDraft(undefined)
    void apply(
      value === 'inherit'
        ? [removeConfig(['web_research'])]
        : [
            setConfig(['web_research', 'mode'], value),
            removeConfig(['web_research', 'allowed_hosts']),
          ],
    )
  }

  return (
    <SettingsSection title="Web research">
      <Stack>
        <ConfigChoice
          label="Web research access"
          value={mode}
          options={options}
          description={'Effective source: ' + sourceLabels[research.source]}
          disabled={disabled}
          onChange={changeMode}
        />
        <Notice tone="muted">Web research: {researchLabel(research.effective)}</Notice>
        {mode === 'allowlist' && (
          <>
            <Field>
              Web research hosts
              <Textarea
                rows={3}
                value={draft ?? policy?.allowed_hosts.join('\n') ?? ''}
                disabled={disabled}
                onChange={(event) => setDraft(event.target.value)}
              />
            </Field>
            <Row>
              <Button
                type="button"
                variant="outline"
                disabled={disabled || draft === undefined || !hostList(draft).length}
                onClick={() => {
                  if (draft === undefined) return
                  void apply([
                    setConfig(['web_research', 'mode'], 'allowlist'),
                    setConfig(['web_research', 'allowed_hosts'], hostList(draft)),
                  ]).then((ok) => {
                    if (ok) setDraft(undefined)
                  })
                }}
              >
                Apply allowlist
              </Button>
              {draft !== undefined && (
                <Button
                  type="button"
                  variant="ghost"
                  disabled={disabled}
                  onClick={() => setDraft(undefined)}
                >
                  Cancel edit
                </Button>
              )}
            </Row>
          </>
        )}
      </Stack>
    </SettingsSection>
  )
}
