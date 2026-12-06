import type { ReactNode } from 'react'

export function StatusLabel({
  tone = 'neutral',
  icon,
  children,
  iconOnly = false,
}: {
  tone?: 'neutral' | 'positive' | 'negative'
  icon?: ReactNode
  children: ReactNode
  iconOnly?: boolean
}) {
  return (
    <span data-slot="status-label" data-tone={tone}>
      {icon}
      <span className={iconOnly ? 'sr-only' : undefined}>{children}</span>
    </span>
  )
}
