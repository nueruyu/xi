import { Button } from './button.js'

export function RetryNotice({
  message,
  label,
  retry,
  disabled,
  className,
  size = 'sm',
}: {
  message: string
  label: string
  retry: () => void
  disabled?: boolean
  className?: string
  size?: 'xs' | 'sm'
}) {
  return (
    <div className={className}>
      <p role="alert">{message}</p>
      <Button type="button" size={size} variant="outline" disabled={disabled} onClick={retry}>
        {label}
      </Button>
    </div>
  )
}
