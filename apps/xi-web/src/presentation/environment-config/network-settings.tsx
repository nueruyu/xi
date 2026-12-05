import { useState } from 'react'
import { Button, Field, Input, Notice, Row, SettingsSection, Stack, Text } from 'coding-agent-ui'
import type { ConfigEdit } from '@/application/environment-config'
import { ConfigChoice } from './config-choice'
import {
  hostList,
  removeConfig,
  setConfig,
  sourceLabels,
  type ConfigSettingsProps,
} from './config-fields'

const path = ['network', 'allowed_https_hosts']
const inheritOptions = [
  { value: 'inherit', label: 'Inherit' },
  { value: 'replace', label: 'Replace' },
] as const

function listEdit(key: string, hosts: string[]): ConfigEdit {
  return hosts.length ? setConfig([...path, key], hosts) : removeConfig([...path, key])
}

export function NetworkSettings({ scope, resolution, disabled, apply }: ConfigSettingsProps) {
  const [input, setInput] = useState('')
  const network = resolution.network
  const policy = network[scope] ?? { inherit: true, add: [], remove: [] }
  const parent = scope === 'environment' ? network.default_hosts : network.environment_hosts

  function access(hosts: string[], allowed: boolean | null) {
    const selected = new Set(hosts)
    const add = policy.add.filter((host) => !selected.has(host))
    const remove = policy.remove.filter((host) => !selected.has(host))
    for (const host of selected) {
      if (allowed === true && (!policy.inherit || !parent.includes(host))) add.push(host)
      if (allowed === false && policy.inherit && parent.includes(host)) remove.push(host)
    }
    return apply([listEdit('add', add), listEdit('remove', remove)])
  }

  function addHosts() {
    if (disabled || !hostList(input).length) return
    void access(hostList(input), true).then((ok) => {
      if (ok) setInput('')
    })
  }

  return (
    <SettingsSection title="Sandbox network">
      <Stack>
        <ConfigChoice
          label="HTTPS host inheritance"
          description="Inherit the parent allowlist or replace it with explicit hosts."
          value={policy.inherit ? 'inherit' : 'replace'}
          options={inheritOptions}
          disabled={disabled}
          onChange={(value) => void apply([setConfig([...path, 'inherit'], value === 'inherit')])}
        />
        <Notice tone="muted">
          VM HTTPS hosts: {network.effective_hosts.join(', ') || 'None (offline)'}
        </Notice>
        {network.hosts.map((host) => {
          const overridden = policy.add.includes(host.host) || policy.remove.includes(host.host)
          return (
            <Row key={host.host} wrap justify="between">
              <Stack gap="xs">
                <code>{host.host}</code>
                <Text tone="muted">
                  {host.allowed ? 'Allowed' : 'Denied'} · {sourceLabels[host.source]}
                </Text>
              </Stack>
              <Row>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={disabled}
                  aria-label={(host.allowed ? 'Deny ' : 'Allow ') + host.host}
                  onClick={() => void access([host.host], !host.allowed)}
                >
                  {host.allowed ? 'Deny' : 'Allow'}
                </Button>
                {overridden && (
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    disabled={disabled}
                    aria-label={'Reset ' + host.host}
                    onClick={() => void access([host.host], null)}
                  >
                    Reset
                  </Button>
                )}
              </Row>
            </Row>
          )
        })}
        <Field>
          Add HTTPS hosts
          <Input
            value={input}
            disabled={disabled}
            placeholder="docs.example.org"
            onChange={(event) => setInput(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === 'Enter') {
                event.preventDefault()
                addHosts()
              }
            }}
          />
        </Field>
        <Row>
          <Button
            type="button"
            variant="outline"
            disabled={disabled || !hostList(input).length}
            onClick={addHosts}
          >
            Add hosts
          </Button>
          <Button
            type="button"
            variant="ghost"
            disabled={disabled}
            onClick={() => void apply([removeConfig(path)])}
          >
            Reset network settings
          </Button>
        </Row>
      </Stack>
    </SettingsSection>
  )
}
