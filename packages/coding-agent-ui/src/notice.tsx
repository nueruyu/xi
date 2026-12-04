import type { ComponentProps } from 'react'
import { cn } from './cn.js'

export function Notice({
  tone = 'info',
  className,
  role,
  ...props
}: ComponentProps<'p'> & { tone?: 'info' | 'warning' | 'error' | 'muted' }) {
  return (
    <p
      data-slot="notice"
      data-tone={tone}
      role={role ?? (tone === 'error' ? 'alert' : tone === 'muted' ? undefined : 'status')}
      className={cn('wrap-anywhere', className)}
      {...props}
    />
  )
}
