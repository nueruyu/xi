import {
  Row,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  Stack,
  Text,
} from 'coding-agent-ui'

export function ConfigChoice<T extends string>({
  label,
  description,
  value,
  options,
  disabled,
  onChange,
}: {
  label: string
  description?: string
  value: T
  options: readonly { value: T; label: string }[]
  disabled: boolean
  onChange: (value: T) => void
}) {
  return (
    <Row wrap justify="between">
      <Stack gap="xs">
        <span>{label}</span>
        {description && <Text tone="muted">{description}</Text>}
      </Stack>
      <Select
        items={[...options]}
        value={value}
        onValueChange={(next) => {
          if (next !== null) onChange(next)
        }}
        disabled={disabled}
      >
        <SelectTrigger aria-label={label}>
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {options.map((option) => (
            <SelectItem key={option.value} value={option.value}>
              {option.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </Row>
  )
}
