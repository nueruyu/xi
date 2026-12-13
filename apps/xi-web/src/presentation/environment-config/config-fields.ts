import type { ConfigEdit, ConfigResolution, ConfigScope } from '@/application/environment-config'

export type ConfigViewScope = ConfigScope | 'effective'

export interface ConfigControls {
  disabled: boolean
  apply: (edits: ConfigEdit[]) => Promise<boolean>
}

export interface ConfigViewProps {
  scope: ConfigViewScope
  resolution: ConfigResolution
  saved?: ConfigResolution
  controls?: ConfigControls
}

export const sourceLabels = {
  default: 'Default',
  environment: 'Environment',
  session: 'Session',
} as const

type Source = keyof typeof sourceLabels

export interface ConfigValue {
  kind: 'allow' | 'deny' | 'ask' | 'none'
  label: string
  source: Source | null
  detail?: string
}

export const operationLabels = {
  read: 'Read',
  'push.managed': 'Push to managed branches',
  'push.create': 'Create remote branches',
  'push.other': 'Push to unmanaged branches',
  create_pull_request: 'Create pull request',
  'pull_request.write.managed': 'Update managed pull requests',
  'pull_request.write.other': 'Update unmanaged pull requests',
  'pull_request.merge': 'Merge pull requests',
  'issue.write': 'Write issues',
  'comment.write': 'Write comments',
} as const

export function setConfig(path: string[], value: NonNullable<ConfigEdit['value']>): ConfigEdit {
  return { op: 'set', path, value }
}

export function removeConfig(path: string[]): ConfigEdit {
  return { op: 'remove', path }
}

export function hostList(value: string) {
  return [
    ...new Set(
      value
        .toLowerCase()
        .split(/[\s,]+/)
        .filter(Boolean),
    ),
  ]
}

export function decisionLabel(value: 'allow' | 'deny' | 'ask') {
  if (value === 'ask') return 'Ask'
  return value === 'allow' ? 'Allow' : 'Deny'
}

export function researchLabel(policy: ConfigResolution['web_research']['effective']) {
  if (policy.mode === 'allowlist') return policy.allowed_hosts.join(', ')
  return policy.mode === 'public' ? 'Public HTTPS' : 'Disabled'
}

export function hostValue(allowed: boolean, source: Source | null): ConfigValue {
  return { kind: allowed ? 'allow' : 'deny', label: allowed ? 'Allowed' : 'Denied', source }
}

export function missingValue(): ConfigValue {
  return { kind: 'none', label: 'Not registered', source: null }
}

// Values come from the server's resolution, not from a client-side policy evaluator.
export function networkValues(resolution: ConfigResolution, scope: ConfigViewScope) {
  const network = resolution.network
  if (scope !== 'environment') {
    return network.hosts.map(({ host, allowed, source }) => ({
      host,
      value: hostValue(allowed, source),
    }))
  }
  const policy = network.environment
  const hosts = [
    ...new Set([
      ...network.default_hosts,
      ...network.environment_hosts,
      ...policy.add,
      ...policy.remove,
    ]),
  ]
  return hosts.map((host) => {
    const overridden =
      policy.add.includes(host) ||
      policy.remove.includes(host) ||
      (!policy.inherit && network.default_hosts.includes(host))
    return {
      host,
      value: hostValue(
        network.environment_hosts.includes(host),
        overridden ? 'environment' : 'default',
      ),
    }
  })
}

export function researchValue(resolution: ConfigResolution, scope: ConfigViewScope): ConfigValue {
  const research = resolution.web_research
  const policy =
    scope === 'environment' ? (research.environment ?? research.default) : research.effective
  const source =
    scope === 'environment' ? (research.environment ? 'environment' : 'default') : research.source
  return {
    kind: policy.mode === 'disabled' ? 'deny' : 'allow',
    label: policy.mode === 'allowlist' ? 'Allowlist' : researchLabel(policy),
    detail: policy.mode === 'allowlist' ? [...policy.allowed_hosts].sort().join(', ') : undefined,
    source,
  }
}

type RepositoryRule = ConfigResolution['repositories'][number]

export function repositoryValue(rule: RepositoryRule, scope: ConfigViewScope): ConfigValue {
  const environment = scope === 'environment'
  const decision = environment ? (rule.environment ?? rule.default) : rule.effective
  const canGrant = environment ? rule.environment === null : rule.can_grant
  return {
    kind: decision,
    label: decision === 'ask' ? 'Ask' : decisionLabel(decision),
    detail: decision === 'ask' ? (canGrant ? 'Session grant allowed' : 'Every time') : undefined,
    source: environment ? (rule.environment === null ? 'default' : 'environment') : rule.source,
  }
}

export function valueDescription(value: ConfigValue) {
  return [value.label, value.detail].filter(Boolean).join(' · ')
}

export function sourceDescription(value: ConfigValue) {
  return value.source === null ? 'Not configured' : sourceLabels[value.source]
}

export function hasChanged(value: ConfigValue, previous?: ConfigValue) {
  return (
    previous !== undefined &&
    (valueDescription(previous) !== valueDescription(value) || previous.source !== value.source)
  )
}
