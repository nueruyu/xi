import type { ControlProps } from '../foundation/index.js'
import type { ComponentProps } from 'react'
import { cn } from '../foundation/index.js'

export function Notice({
  tone = 'info',
  preserveWhitespace = false,
  role,
  ...props
}: ControlProps<ComponentProps<'p'>> & {
  tone?: 'info' | 'warning' | 'error' | 'muted'
  preserveWhitespace?: boolean
}) {
  return (
    <p
      data-slot="notice"
      data-tone={tone}
      role={role ?? (tone === 'error' ? 'alert' : tone === 'muted' ? undefined : 'status')}
      className={cn('wrap-anywhere', preserveWhitespace && 'whitespace-pre-wrap')}
      {...props}
    />
  )
}
