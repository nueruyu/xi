import type { ControlProps } from '../foundation/index.js'
import type { ComponentProps } from 'react'

export function StatusIndicator({
  tone = 'neutral',
  ...props
}: ControlProps<ComponentProps<'span'>> & {
  tone?: 'neutral' | 'active' | 'success' | 'warning' | 'error'
}) {
  return <span data-slot="status-indicator" data-tone={tone} className="ui-status" {...props} />
}

export function ActivityIndicator({ children, ...props }: ControlProps<ComponentProps<'span'>>) {
  return (
    <span data-slot="activity-indicator" role="status" className="ui-activity-indicator" {...props}>
      <span aria-hidden="true">
        <i />
        <i />
        <i />
      </span>
      {children}
    </span>
  )
}
