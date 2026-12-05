import type { ConfigEdit, ConfigResolution, ConfigScope } from '@/application/environment-config'

export interface ConfigSettingsProps {
  scope: ConfigScope
  resolution: ConfigResolution
  disabled: boolean
  apply: (edits: ConfigEdit[]) => Promise<boolean>
}

export const sourceLabels = {
  default: 'Default',
  environment: 'Environment',
  session: 'Session',
} as const

export const operationLabels = {
  read: 'Read',
  'push.session_branch': 'Push to session branch',
  'push.other_branches': 'Push to other branches',
  create_pull_request: 'Create pull request',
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

export function decisionLabel(value: 'allow' | 'deny' | 'ask', canGrant = false) {
  if (value === 'ask') return canGrant ? 'Ask (session grant allowed)' : 'Ask every time'
  return value === 'allow' ? 'Allow' : 'Deny'
}

export function researchLabel(policy: ConfigResolution['web_research']['effective']) {
  if (policy.mode === 'allowlist') return policy.allowed_hosts.join(', ')
  return policy.mode === 'public' ? 'Public HTTPS' : 'Disabled'
}
