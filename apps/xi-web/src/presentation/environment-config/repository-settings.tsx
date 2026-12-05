import { Notice, Panel, SettingsSection, Stack } from 'coding-agent-ui'
import { ConfigChoice } from './config-choice'
import {
  decisionLabel,
  operationLabels,
  removeConfig,
  setConfig,
  sourceLabels,
  type ConfigSettingsProps,
} from './config-fields'

type Decision = 'inherit' | 'allow' | 'ask' | 'deny'

export function RepositorySettings({ scope, resolution, disabled, apply }: ConfigSettingsProps) {
  const repositories = [...new Set(resolution.repositories.map((rule) => rule.repository))]
  return (
    <SettingsSection title="Repository permissions">
      {!repositories.length && (
        <Notice tone="muted">Add a repository to configure permissions.</Notice>
      )}
      <Stack>
        {repositories.map((repository) => (
          <Panel key={repository}>
            <Stack>
              <strong>{repository}</strong>
              {resolution.repositories
                .filter((rule) => rule.repository === repository)
                .map((rule) => {
                  const parent =
                    scope === 'session' ? (rule.environment ?? rule.default) : rule.default
                  const parentCanGrant =
                    parent === 'ask' && (scope === 'environment' || rule.environment === null)
                  const options: { value: Decision; label: string }[] = [
                    {
                      value: 'inherit',
                      label: 'Inherit (' + decisionLabel(parent, parentCanGrant) + ')',
                    },
                    { value: 'allow', label: 'Allow' },
                    { value: 'ask', label: 'Ask every time' },
                    { value: 'deny', label: 'Deny' },
                  ]
                  const path = ['repositories', repository, ...rule.operation.split('.')]
                  return (
                    <ConfigChoice
                      key={rule.operation}
                      label={operationLabels[rule.operation]}
                      description={
                        decisionLabel(rule.effective, rule.can_grant) +
                        ' · ' +
                        sourceLabels[rule.source]
                      }
                      value={rule[scope] ?? 'inherit'}
                      options={options}
                      disabled={disabled}
                      onChange={(value) =>
                        void apply([
                          value === 'inherit' ? removeConfig(path) : setConfig(path, value),
                        ])
                      }
                    />
                  )
                })}
            </Stack>
          </Panel>
        ))}
      </Stack>
    </SettingsSection>
  )
}
