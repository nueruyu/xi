import { GitBranch } from 'lucide-react'
import { Disclosure, Notice, SettingsGroup, SettingsSection, Stack } from 'coding-agent-ui'
import { ConfigChoice } from './config-choice'
import { ConfigRow } from './config-row'
import {
  decisionLabel,
  missingValue,
  operationLabels,
  removeConfig,
  repositoryValue,
  setConfig,
  type ConfigViewProps,
} from './config-fields'

type Decision = 'inherit' | 'allow' | 'ask' | 'deny'

const options: { value: Decision; label: string }[] = [
  { value: 'inherit', label: 'Inherit' },
  { value: 'allow', label: 'Allow' },
  { value: 'ask', label: 'Ask' },
  { value: 'deny', label: 'Deny' },
]

export function RepositorySettings({ scope, resolution, saved, controls }: ConfigViewProps) {
  const rules = resolution.repositories
  const previous = saved?.repositories ?? []
  const repositories = [...new Set([...rules, ...previous].map((rule) => rule.repository))]
  return (
    <SettingsSection title="Repository permissions" icon={<GitBranch aria-hidden="true" />}>
      {!repositories.length && <Notice tone="muted">No repositories configured.</Notice>}
      <Stack>
        {repositories.map((repository) => {
          const current = rules.filter((rule) => rule.repository === repository)
          const before = previous.filter((rule) => rule.repository === repository)
          return (
            <Disclosure
              key={repository}
              variant="settings"
              summary={<strong>{repository}</strong>}
              open
            >
              <SettingsGroup>
                {(current.length ? current : before).map((rule) => {
                  const oldRule = before.find((item) => item.operation === rule.operation)
                  const value = current.length ? repositoryValue(rule, scope) : missingValue()
                  const path = ['repositories', repository, ...rule.operation.split('.')]
                  const parent =
                    scope === 'session' ? (rule.environment ?? rule.default) : rule.default
                  const choices = options.map((option) =>
                    option.value === 'inherit'
                      ? {
                          ...option,
                          label:
                            'Inherit (' + (parent === 'ask' ? 'Ask' : decisionLabel(parent)) + ')',
                        }
                      : option,
                  )
                  return (
                    <ConfigRow
                      key={rule.operation}
                      label={operationLabels[rule.operation]}
                      value={value}
                      scope={scope}
                      previous={
                        saved
                          ? oldRule
                            ? repositoryValue(oldRule, 'effective')
                            : missingValue()
                          : undefined
                      }
                    >
                      {controls && scope !== 'effective' && (
                        <ConfigChoice
                          label={repository + ': ' + operationLabels[rule.operation]}
                          value={rule[scope] ?? 'inherit'}
                          options={choices}
                          displayLabel={value.label}
                          disabled={controls.disabled}
                          onReset={
                            rule[scope] === null
                              ? undefined
                              : () => void controls.apply([removeConfig(path)])
                          }
                          onChange={(next) =>
                            void controls.apply([
                              next === 'inherit' ? removeConfig(path) : setConfig(path, next),
                            ])
                          }
                        />
                      )}
                    </ConfigRow>
                  )
                })}
              </SettingsGroup>
            </Disclosure>
          )
        })}
      </Stack>
    </SettingsSection>
  )
}
