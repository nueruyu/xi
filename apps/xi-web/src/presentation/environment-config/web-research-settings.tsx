import { useState } from 'react'
import { Search, X } from 'lucide-react'
import { Button, Notice, SettingsGroup, SettingsSection, SettingRow } from 'coding-agent-ui'
import { ConfigChoice } from './config-choice'
import { ConfigRow } from './config-row'
import { HostAddRow } from './host-add-row'
import {
  hostValue,
  removeConfig,
  researchValue,
  setConfig,
  type ConfigViewProps,
} from './config-fields'

type Mode = 'inherit' | 'public' | 'allowlist' | 'disabled'
const path = ['web_research']

export function WebResearchSettings({ scope, resolution, saved, controls }: ConfigViewProps) {
  const [selectingAllowlist, setSelectingAllowlist] = useState(false)
  const research = resolution.web_research
  const policy = scope === 'effective' ? null : research[scope]
  const parent = scope === 'session' ? (research.environment ?? research.default) : research.default
  const effective = scope === 'environment' ? (policy ?? research.default) : research.effective
  const value = researchValue(resolution, scope)
  const mode: Mode = selectingAllowlist ? 'allowlist' : (policy?.mode ?? 'inherit')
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
  const hosts = effective.mode === 'allowlist' ? effective.allowed_hosts : []
  const showHosts = effective.mode === 'allowlist' || selectingAllowlist

  async function saveHosts(next: string[]) {
    if (!controls || controls.disabled) return false
    // An empty allowlist is not a valid policy. Removing its final host disables
    // web research rather than silently widening access.
    const edits = next.length
      ? [
          setConfig([...path, 'mode'], 'allowlist'),
          setConfig([...path, 'allowed_hosts'], [...new Set(next)]),
        ]
      : [setConfig([...path, 'mode'], 'disabled'), removeConfig([...path, 'allowed_hosts'])]
    const ok = await controls.apply(edits)
    if (ok) setSelectingAllowlist(false)
    return ok
  }

  function reset() {
    setSelectingAllowlist(false)
    if (controls && policy) void controls.apply([removeConfig(path)])
  }

  function changeMode(next: Mode) {
    if (!controls) return
    if (next === 'allowlist') {
      if (hosts.length) void saveHosts(hosts)
      else setSelectingAllowlist(true)
      return
    }
    setSelectingAllowlist(false)
    void controls.apply(
      next === 'inherit'
        ? [removeConfig(path)]
        : [setConfig([...path, 'mode'], next), removeConfig([...path, 'allowed_hosts'])],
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
              onReset={policy || selectingAllowlist ? reset : undefined}
            />
          )}
        </ConfigRow>
        {showHosts &&
          hosts.map((host) => (
            <ConfigRow key={host} label={host} value={hostValue(true, value.source)} scope={scope}>
              {controls && (
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-sm"
                  aria-label={'Remove ' + host}
                  title={
                    hosts.length === 1
                      ? 'Remove last host and disable web research.'
                      : 'Remove ' + host
                  }
                  disabled={controls.disabled}
                  onClick={() => void saveHosts(hosts.filter((item) => item !== host))}
                >
                  <X aria-hidden="true" />
                </Button>
              )}
            </ConfigRow>
          ))}
        {controls && selectingAllowlist && (
          <SettingRow label={<Notice tone="muted">Add a host to enable the allowlist.</Notice>} />
        )}
        {controls && showHosts && (
          <HostAddRow
            label="Add web research hosts"
            actionLabel="Add web research hosts"
            disabled={controls.disabled}
            onAdd={(added) => saveHosts([...hosts, ...added])}
          />
        )}
      </SettingsGroup>
    </SettingsSection>
  )
}
