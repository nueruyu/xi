import { useState } from 'react'
import { Button, DataTable, Notice, Row, SettingsSection, Stack } from 'coding-agent-ui'
import type { ConfigResolution, ConfigScope } from '@/application/environment-config'
import { decisionLabel, operationLabels, researchLabel, sourceLabels } from './config-fields'

interface ConfigRow {
  key: string
  setting: string
  defaultValue: string
  environment: string
  session: string
  effective: string
  source: string
}

function access(allowed: boolean) {
  return allowed ? 'Allowed' : 'Denied'
}

function rows(resolution: ConfigResolution): ConfigRow[] {
  const { network, web_research: research, repositories } = resolution
  return [
    ...network.hosts.map((host) => ({
      key: 'host:' + host.host,
      setting: 'HTTPS · ' + host.host,
      defaultValue: access(network.default_hosts.includes(host.host)),
      environment: access(network.environment_hosts.includes(host.host)),
      session: network.session ? access(host.allowed) : '—',
      effective: access(host.allowed),
      source: sourceLabels[host.source],
    })),
    {
      key: 'research',
      setting: 'Web research',
      defaultValue: researchLabel(research.default),
      environment: research.environment ? researchLabel(research.environment) : 'Inherit',
      session: research.session ? researchLabel(research.session) : 'Inherit',
      effective: researchLabel(research.effective),
      source: sourceLabels[research.source],
    },
    ...repositories.map((rule) => ({
      key: 'repository:' + rule.repository + ':' + rule.operation,
      setting: rule.repository + ' · ' + operationLabels[rule.operation],
      defaultValue: decisionLabel(rule.default, rule.default === 'ask'),
      environment: rule.environment ? decisionLabel(rule.environment) : 'Inherit',
      session: rule.session ? decisionLabel(rule.session) : 'Inherit',
      effective: decisionLabel(rule.effective, rule.can_grant),
      source: sourceLabels[rule.source],
    })),
  ]
}

function compare(resolution: ConfigResolution, saved?: ConfigResolution) {
  const draft = rows(resolution)
  const before = new Map(saved ? rows(saved).map((row) => [row.key, row]) : [])
  const after = new Set(draft.map((row) => row.key))
  // Keep removed hosts and repositories visible in the comparison.
  for (const row of before.values()) {
    if (!after.has(row.key)) {
      draft.push({
        ...row,
        environment: '—',
        session: '—',
        effective: row.key.startsWith('host:') ? 'Denied' : 'Not registered',
        source: '—',
      })
    }
  }
  return draft.map((row) => {
    const previous = before.get(row.key)
    const oldValue =
      previous?.effective ?? (row.key.startsWith('host:') ? 'Denied' : 'Not registered')
    return {
      ...row,
      previous: saved ? oldValue : '—',
      changed: !!saved && (oldValue !== row.effective || (previous?.source ?? '—') !== row.source),
    }
  })
}

export function EffectiveConfig({
  scope,
  resolution,
  saved,
}: {
  scope: ConfigScope
  resolution: ConfigResolution
  saved?: ConfigResolution
}) {
  const [changesOnly, setChangesOnly] = useState(false)
  const all = compare(resolution, saved)
  const changed = all.filter((row) => row.changed)
  const visible = changesOnly && saved ? changed : all
  const columns = [
    'Setting',
    'Default',
    'Environment',
    ...(scope === 'session' ? ['Session'] : []),
    'Effective',
    'Source',
    'Before save',
  ]

  return (
    <SettingsSection title="Effective configuration">
      <Stack>
        <Notice tone="muted">
          {saved
            ? changed.length + ' effective settings or sources changed.'
            : 'The saved configuration is not available for comparison.'}
        </Notice>
        <Row>
          <Button
            type="button"
            size="sm"
            variant={changesOnly ? 'outline' : 'secondary'}
            aria-pressed={!changesOnly}
            onClick={() => setChangesOnly(false)}
          >
            All settings
          </Button>
          <Button
            type="button"
            size="sm"
            variant={changesOnly ? 'secondary' : 'outline'}
            disabled={!saved}
            aria-pressed={changesOnly}
            onClick={() => setChangesOnly(true)}
          >
            Changes only
          </Button>
        </Row>
        {visible.length ? (
          <DataTable
            label="Effective configuration"
            columns={columns}
            rows={visible.map((row) => ({
              key: row.key,
              cells: [
                row.setting,
                row.defaultValue,
                row.environment,
                ...(scope === 'session' ? [row.session] : []),
                row.changed ? <strong>{row.effective}</strong> : row.effective,
                row.source,
                row.changed ? row.previous : '—',
              ],
            }))}
          />
        ) : (
          <Notice tone="muted">No effective changes.</Notice>
        )}
      </Stack>
    </SettingsSection>
  )
}
