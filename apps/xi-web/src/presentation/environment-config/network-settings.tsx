import { Globe } from 'lucide-react'
import { ResetButton, SettingsGroup, SettingsSection, SettingRow, Switch } from 'coding-agent-ui'
import type { ConfigEdit } from '@/application/environment-config'
import { ConfigChoice } from './config-choice'
import { ConfigRow } from './config-row'
import { HostAddRow } from './host-add-row'
import {
  hostValue,
  networkValues,
  removeConfig,
  setConfig,
  type ConfigViewProps,
} from './config-fields'

const path = ['network', 'allowed_https_hosts']
const inheritOptions = [
  { value: 'inherit', label: 'Inherit' },
  { value: 'replace', label: 'Replace' },
] as const

function listEdit(key: string, hosts: string[]): ConfigEdit {
  return hosts.length ? setConfig([...path, key], hosts) : removeConfig([...path, key])
}

export function NetworkSettings({ scope, resolution, saved, controls }: ConfigViewProps) {
  const network = resolution.network
  const policy = (scope === 'effective' ? null : network[scope]) ?? {
    inherit: true,
    add: [],
    remove: [],
  }
  const parent = scope === 'environment' ? network.default_hosts : network.environment_hosts
  const hosts = networkValues(resolution, scope)
  const previous = new Map(
    saved ? networkValues(saved, 'effective').map(({ host, value }) => [host, value]) : [],
  )
  for (const host of previous.keys()) {
    if (!hosts.some((entry) => entry.host === host)) {
      hosts.push({ host, value: hostValue(false, null) })
    }
  }
  const overridden = !policy.inherit || policy.add.length > 0 || policy.remove.length > 0

  function access(selectedHosts: string[], allowed: boolean | null) {
    if (!controls || controls.disabled) return Promise.resolve(false)
    const selected = new Set(selectedHosts)
    const add = policy.add.filter((host) => !selected.has(host))
    const remove = policy.remove.filter((host) => !selected.has(host))
    for (const host of selected) {
      if (allowed === true && (!policy.inherit || !parent.includes(host))) add.push(host)
      if (allowed === false && policy.inherit && parent.includes(host)) remove.push(host)
    }
    return controls.apply([listEdit('add', add), listEdit('remove', remove)])
  }

  return (
    <SettingsSection title="Sandbox network" icon={<Globe aria-hidden="true" />}>
      <SettingsGroup>
        {scope !== 'effective' && (
          <SettingRow
            label="HTTPS hosts"
            details={
              policy.inherit ? 'Uses the parent allowlist.' : 'Uses only explicitly added hosts.'
            }
          >
            {controls ? (
              <ConfigChoice
                label="HTTPS host inheritance"
                value={policy.inherit ? 'inherit' : 'replace'}
                options={inheritOptions}
                disabled={controls.disabled}
                onChange={(value) =>
                  void controls.apply([setConfig([...path, 'inherit'], value === 'inherit')])
                }
                resetLabel="Reset network settings"
                onReset={overridden ? () => void controls.apply([removeConfig(path)]) : undefined}
              />
            ) : (
              <span>{policy.inherit ? 'Inherit' : 'Replace'}</span>
            )}
          </SettingRow>
        )}
        {hosts.map(({ host, value }) => {
          const allowed = value.kind === 'allow'
          const overridden = policy.add.includes(host) || policy.remove.includes(host)
          return (
            <ConfigRow
              key={host}
              label={host}
              value={value}
              scope={scope}
              previous={saved ? (previous.get(host) ?? hostValue(false, null)) : undefined}
            >
              {controls && (
                <>
                  {overridden && (
                    <ResetButton
                      label={'Reset ' + host}
                      disabled={controls.disabled}
                      onReset={() => void access([host], null)}
                    />
                  )}
                  <Switch
                    label={'Allow ' + host}
                    checked={allowed}
                    disabled={controls.disabled}
                    onChange={(next) => void access([host], next)}
                  />
                </>
              )}
            </ConfigRow>
          )
        })}
        {!hosts.length && <SettingRow label="No HTTPS hosts configured" />}
        {controls && (
          <HostAddRow
            label="Add HTTPS hosts"
            actionLabel="Add sandbox hosts"
            disabled={controls.disabled}
            onAdd={(hosts) => access(hosts, true)}
          />
        )}
      </SettingsGroup>
    </SettingsSection>
  )
}
