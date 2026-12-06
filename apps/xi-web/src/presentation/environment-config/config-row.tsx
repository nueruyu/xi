import { Ban, CircleCheck, CircleHelp, MinusCircle } from 'lucide-react'
import type { ReactNode } from 'react'
import { DetailMarker, SettingRow, Stack, StatusLabel } from 'coding-agent-ui'
import {
  hasChanged,
  sourceDescription,
  valueDescription,
  type ConfigValue,
  type ConfigViewScope,
} from './config-fields'

const presentation = {
  allow: { icon: CircleCheck, tone: 'positive' },
  deny: { icon: Ban, tone: 'negative' },
  ask: { icon: CircleHelp, tone: 'neutral' },
  none: { icon: MinusCircle, tone: 'neutral' },
} as const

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
  const { icon: Icon, tone } = presentation[value.kind]
  const changed = scope === 'effective' && hasChanged(value, previous)
  const source =
    scope === 'effective'
      ? undefined
      : value.source === scope
        ? 'Override'
        : 'Inherited · ' + sourceDescription(value)
  const description = [source, value.detail].filter(Boolean).join(' · ')
  return (
    <SettingRow
      label={label}
      leading={
        <StatusLabel tone={tone} icon={<Icon aria-hidden="true" />} iconOnly>
          {value.label}
        </StatusLabel>
      }
      description={description || undefined}
      highlighted={changed}
    >
      {children ?? <StatusLabel tone={tone}>{value.label}</StatusLabel>}
      {changed && previous && (
        <DetailMarker label={'Change details for ' + label}>
          <Stack gap="xs">
            <strong>Unsaved change</strong>
            <span>Before: {valueDescription(previous)}</span>
            <span>Effective: {valueDescription(value)}</span>
            <span>Previous source: {sourceDescription(previous)}</span>
            <span>Source: {sourceDescription(value)}</span>
          </Stack>
        </DetailMarker>
      )}
    </SettingRow>
  )
}
