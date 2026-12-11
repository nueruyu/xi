import type { ApiSchemas } from '@xi/api-client'
import { Info } from 'lucide-react'
import { useModelProfiles } from '@/application/run'
import {
  Button,
  DetailPopover,
  Row,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  Stack,
  Text,
} from 'coding-agent-ui'

type ModelProfile = ApiSchemas['ModelProfile']

const profileLabels: Record<ModelProfile, string> = { low: 'Low', medium: 'Medium', high: 'High' }
const profileOptions = (['low', 'medium', 'high'] as const).map((value) => ({
  value,
  label: profileLabels[value],
}))

function ModelProfileDetails({ selected }: { selected: ModelProfile }) {
  const { data: profiles, isError, isFetching, refetch } = useModelProfiles()
  return (
    <Stack gap="sm">
      <strong>New run model profiles</strong>
      <Text as="p" tone="muted">
        For new runs only. Doesn’t change follow-ups or summaries.
      </Text>
      {isError ? (
        <Stack gap="xs" align="start">
          <p role="status">Could not load model profiles.</p>
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={isFetching}
            onClick={() => void refetch()}
          >
            {isFetching ? 'Retrying…' : 'Try again'}
          </Button>
        </Stack>
      ) : profiles ? (
        <Stack gap="sm" role="list" aria-label="Model profiles">
          {profiles.map(({ profile, model, reasoningEffort }) => (
            <Stack key={profile} gap="xs" role="listitem" aria-current={profile === selected}>
              <Row gap="xs" wrap>
                <strong>{profileLabels[profile]}</strong>
                {profile === selected && <Text tone="muted">(Selected)</Text>}
              </Row>
              <span>{model}</span>
              <Text tone="muted">Reasoning effort: {reasoningEffort ?? 'Provider default'}</Text>
            </Stack>
          ))}
        </Stack>
      ) : (
        <p role="status">Loading model profiles…</p>
      )}
    </Stack>
  )
}

export function ModelProfileSelector({
  value,
  onChange,
  disabled,
}: {
  value: ModelProfile
  onChange: (profile: ModelProfile) => void
  disabled: boolean
}) {
  return (
    <Row gap="xs">
      <Select
        items={profileOptions}
        value={value}
        onValueChange={(profile) => {
          if (profile !== null) onChange(profile)
        }}
        disabled={disabled}
      >
        <SelectTrigger aria-label="New run model profile" size="sm">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {profileOptions.map(({ value, label }) => (
            <SelectItem key={value} value={value}>
              {label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      <DetailPopover
        label="New run model profile details"
        trigger={<Info size={16} aria-hidden="true" />}
      >
        <ModelProfileDetails selected={value} />
      </DetailPopover>
    </Row>
  )
}
