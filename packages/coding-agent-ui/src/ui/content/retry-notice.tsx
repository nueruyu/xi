import { Button } from '../controls/index.js'
import { Notice } from './notice.js'
import { Row } from '../layout/index.js'

export function RetryNotice({
  message,
  label,
  retry,
  disabled,
  size = 'sm',
}: {
  message: string
  label: string
  retry: () => void
  disabled?: boolean
  size?: 'xs' | 'sm'
}) {
  return (
    <Row wrap>
      <Notice tone="error">{message}</Notice>
      <Button type="button" size={size} variant="outline" disabled={disabled} onClick={retry}>
        {label}
      </Button>
    </Row>
  )
}
