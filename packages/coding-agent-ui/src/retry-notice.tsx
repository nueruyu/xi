import { Button } from './button.js'
import { Notice } from './notice.js'
import { Row } from './layout.js'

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
    <Row wrap className={className}>
      <Notice tone="error">{message}</Notice>
      <Button type="button" size={size} variant="outline" disabled={disabled} onClick={retry}>
        {label}
      </Button>
    </Row>
  )
}
