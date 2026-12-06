import {
  ResetButton,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from 'coding-agent-ui'

export function ConfigChoice<T extends string>({
  label,
  value,
  displayLabel,
  options,
  disabled,
  onChange,
  onReset,
  resetLabel,
}: {
  label: string
  value: T
  displayLabel?: string
  options: readonly { value: T; label: string }[]
  disabled: boolean
  onChange: (value: T) => void
  onReset?: () => void
  resetLabel?: string
}) {
  return (
    <>
      {onReset && (
        <ResetButton
          label={resetLabel ?? 'Reset ' + label}
          disabled={disabled}
          onReset={onReset}
        />
      )}
      <Select
        items={[...options]}
        value={value}
        onValueChange={(next) => {
          if (next !== null) onChange(next)
        }}
        disabled={disabled}
      >
        <SelectTrigger aria-label={label} size="sm">
          <SelectValue>{displayLabel}</SelectValue>
        </SelectTrigger>
        <SelectContent>
          {options.map((option) => (
            <SelectItem key={option.value} value={option.value}>
              {option.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </>
  )
}
