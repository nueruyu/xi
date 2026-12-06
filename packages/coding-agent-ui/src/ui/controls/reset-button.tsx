import { RotateCcw } from 'lucide-react'
import { Button } from './button.js'

export function ResetButton({
  label,
  disabled,
  onReset,
}: {
  label: string
  disabled?: boolean
  onReset: () => void
}) {
  return (
    <Button
      type="button"
      size="icon-sm"
      variant="ghost"
      aria-label={label}
      title={label}
      disabled={disabled}
      onClick={onReset}
    >
      <RotateCcw aria-hidden="true" />
    </Button>
  )
}
