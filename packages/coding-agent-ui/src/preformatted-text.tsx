import type { ComponentProps } from 'react'
import { cn } from './cn.js'

export function PreformattedText({
  variant = 'plain',
  className,
  ...props
}: ComponentProps<'pre'> & { variant?: 'plain' | 'surface' }) {
  return (
    <pre
      data-slot="preformatted-text"
      data-variant={variant}
      className={cn('ui-preformatted', className)}
      {...props}
    />
  )
}
