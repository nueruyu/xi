import { useState } from 'react'
import { Search } from 'lucide-react'
import {
  Button,
  Field,
  Row,
  SettingsGroup,
  SettingsSection,
  SettingRow,
  Textarea,
} from 'coding-agent-ui'
import { ConfigChoice } from './config-choice'
import { ConfigRow } from './config-row'
import {
  hostList,
  removeConfig,
  researchValue,
  setConfig,
  type ConfigViewProps,
} from './config-fields'

type Mode = 'inherit' | 'public' | 'allowlist' | 'disabled'

export function WebResearchSettings({ scope, resolution, saved, controls }: ConfigViewProps) {
  const [draft, setDraft] = useState<string>()
  const research = resolution.web_research
  const policy = scope === 'effective' ? null : research[scope]
  const parent = scope === 'session' ? (research.environment ?? research.default) : research.default
  const mode: Mode = draft !== undefined ? 'allowlist' : (policy?.mode ?? 'inherit')
  const options: { value: Mode; label: string }[] = [
    {
      value: 'inherit',
      label:
        'Inherit (' +
        (parent.mode === 'allowlist'
          ? 'Allowlist'
          : parent.mode === 'public'
            ? 'Public HTTPS'
            : 'Disabled') +
        ')',
    },
    { value: 'public', label: 'Public HTTPS' },
    { value: 'allowlist', label: 'Allowlist' },
    { value: 'disabled', label: 'Disabled' },
  ]
  const value = researchValue(resolution, scope)

  function changeMode(next: Mode) {
    if (!controls) return
    if (next === 'allowlist') {
      setDraft((policy?.allowed_hosts ?? parent.allowed_hosts).join('\n'))
      return
    }
    setDraft(undefined)
    void controls.apply(
      next === 'inherit'
        ? [removeConfig(['web_research'])]
        : [
            setConfig(['web_research', 'mode'], next),
            removeConfig(['web_research', 'allowed_hosts']),
          ],
    )
  }

  return (
    <SettingsSection title="Web research" icon={<Search aria-hidden="true" />}>
      <SettingsGroup>
        <ConfigRow
          label="Access"
          value={value}
          scope={scope}
          previous={saved ? researchValue(saved, 'effective') : undefined}
        >
          {controls && (
            <ConfigChoice
              label="Web research access"
              value={mode}
              options={options}
              disabled={controls.disabled}
              onChange={changeMode}
            />
          )}
        </ConfigRow>
        {controls && mode === 'allowlist' && (
          <SettingRow
            label={
              <Field>
                Web research hosts
                <Textarea
                  rows={3}
                  value={draft ?? policy?.allowed_hosts.join('\n') ?? ''}
                  disabled={controls.disabled}
                  onChange={(event) => setDraft(event.target.value)}
                />
              </Field>
            }
          >
            <Row wrap>
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={controls.disabled || draft === undefined || !hostList(draft).length}
                onClick={() => {
                  if (draft === undefined) return
                  void controls
                    .apply([
                      setConfig(['web_research', 'mode'], 'allowlist'),
                      setConfig(['web_research', 'allowed_hosts'], hostList(draft)),
                    ])
                    .then((ok) => {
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
                  size="sm"
                  disabled={controls.disabled}
                  onClick={() => setDraft(undefined)}
                >
                  Cancel edit
                </Button>
              )}
            </Row>
          </SettingRow>
        )}
      </SettingsGroup>
    </SettingsSection>
  )
}
