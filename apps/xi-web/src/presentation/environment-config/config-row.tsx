import { Ban, CircleCheck, CircleHelp, MinusCircle } from 'lucide-react'
import type { ReactNode } from 'react'
import {
  ChangeComparison,
  DetailPopover,
  SettingRow,
  Stack,
  StatusLabel,
  Text,
} from 'coding-agent-ui'
import {
  hasChanged,
  sourceDescription,
  type ConfigValue,
  type ConfigViewScope,
} from './config-fields'

const presentation = {
  allow: { icon: CircleCheck, tone: 'positive' },
  deny: { icon: Ban, tone: 'negative' },
  ask: { icon: CircleHelp, tone: 'neutral' },
  none: { icon: MinusCircle, tone: 'neutral' },
} as const

function ValueStatus({ value, iconOnly = false }: { value: ConfigValue; iconOnly?: boolean }) {
  const { icon: Icon, tone } = presentation[value.kind]
  return (
    <StatusLabel tone={tone} icon={<Icon aria-hidden="true" />} iconOnly={iconOnly}>
      {value.label}
    </StatusLabel>
  )
}

function ValueDetails({ value }: { value: ConfigValue }) {
  return (
    <Stack gap="xs">
      <ValueStatus value={value} />
      {value.detail && <Text>{value.detail}</Text>}
      <Text tone="muted">{sourceDescription(value)}</Text>
    </Stack>
  )
}

export function ConfigRow({
  label,
  value,
  scope,
  previous,
  children,
}: {
  label: string
  value: ConfigValue
  scope: ConfigViewScope
  previous?: ConfigValue
  children?: ReactNode
}) {
  const changed = scope === 'effective' && hasChanged(value, previous)
  const source =
    scope === 'effective' || value.source === null
      ? undefined
      : value.source === scope
        ? 'Override'
        : 'Inherited'
  return (
    <SettingRow
      label={label}
      highlighted={scope === 'effective' ? changed : undefined}
      leading={
        <DetailPopover
          label={(changed ? 'Change details for ' : 'Details for ') + label}
          trigger={<ValueStatus value={value} iconOnly />}
        >
          <Stack gap="sm">
            <strong>{label}</strong>
            {changed && previous ? (
              <>
                <Text tone="muted">Unsaved change</Text>
                <ChangeComparison
                  before={<ValueDetails value={previous} />}
                  after={<ValueDetails value={value} />}
                />
              </>
            ) : (
              <>
                <ValueDetails value={value} />
                {source && <Text tone="muted">{source}</Text>}
              </>
            )}
          </Stack>
        </DetailPopover>
      }
    >
      {children ?? <StatusLabel tone={presentation[value.kind].tone}>{value.label}</StatusLabel>}
    </SettingRow>
  )
}
