import type { ComponentProps } from 'react'
import { cn } from './cn.js'

export function StatusIndicator({
  tone = 'neutral',
  className,
  ...props
}: ComponentProps<'span'> & { tone?: 'neutral' | 'active' | 'success' | 'warning' | 'error' }) {
  return (
    <span
      data-slot="status-indicator"
      data-tone={tone}
      className={cn('ui-status', className)}
      {...props}
    />
  )
}

export function ActivityIndicator({ className, children, ...props }: ComponentProps<'span'>) {
  return (
    <span
      data-slot="activity-indicator"
      role="status"
      className={cn('ui-activity-indicator', className)}
      {...props}
    >
      <span aria-hidden="true">
        <i />
        <i />
        <i />
      </span>
      {children}
    </span>
  )
}
