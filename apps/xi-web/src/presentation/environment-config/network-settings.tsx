import { useState } from 'react'
import { Globe, Plus, RotateCcw } from 'lucide-react'
import { Button, Input, SettingsGroup, SettingsSection, SettingRow, Switch } from 'coding-agent-ui'
import type { ConfigEdit } from '@/application/environment-config'
import { ConfigChoice } from './config-choice'
import { ConfigRow } from './config-row'
import {
  hostList,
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
  const [input, setInput] = useState('')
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

  function addHosts() {
    if (controls?.disabled || !hostList(input).length) return
    void access(hostList(input), true).then((ok) => {
      if (ok) setInput('')
    })
  }

  return (
    <SettingsSection title="Sandbox network" icon={<Globe aria-hidden="true" />}>
      <SettingsGroup>
        {scope !== 'effective' && (
          <SettingRow label="HTTPS hosts">
            {controls ? (
              <>
                <ConfigChoice
                  label="HTTPS host inheritance"
                  value={policy.inherit ? 'inherit' : 'replace'}
                  options={inheritOptions}
                  disabled={controls.disabled}
                  onChange={(value) =>
                    void controls.apply([setConfig([...path, 'inherit'], value === 'inherit')])
                  }
                />
                {overridden && (
                  <Button
                    type="button"
                    size="icon-sm"
                    variant="ghost"
                    aria-label="Reset network settings"
                    title="Reset network settings"
                    disabled={controls.disabled}
                    onClick={() => void controls.apply([removeConfig(path)])}
                  >
                    <RotateCcw />
                  </Button>
                )}
              </>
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
                  <Switch
                    label={'Allow ' + host}
                    checked={allowed}
                    disabled={controls.disabled}
                    onChange={(next) => void access([host], next)}
                  />
                  {overridden && (
                    <Button
                      type="button"
                      size="icon-sm"
                      variant="ghost"
                      disabled={controls.disabled}
                      aria-label={'Reset ' + host}
                      title={'Reset ' + host}
                      onClick={() => void access([host], null)}
                    >
                      <RotateCcw />
                    </Button>
                  )}
                </>
              )}
            </ConfigRow>
          )
        })}
        {!hosts.length && <SettingRow label="No HTTPS hosts configured" />}
        {controls && (
          <SettingRow
            label={
              <Input
                aria-label="Add HTTPS hosts"
                value={input}
                disabled={controls.disabled}
                placeholder="Hostname"
                onChange={(event) => setInput(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter') {
                    event.preventDefault()
                    addHosts()
                  }
                }}
              />
            }
          >
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={controls.disabled || !hostList(input).length}
              onClick={addHosts}
            >
              <Plus /> Add
            </Button>
          </SettingRow>
        )}
      </SettingsGroup>
    </SettingsSection>
  )
}
