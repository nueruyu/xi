import type { ComponentProps, ReactNode } from 'react'
import { ChevronRight } from 'lucide-react'
import { cn } from './cn.js'

export function Disclosure({
  summary,
  children,
  className,
  variant = 'plain',
  chevron = true,
  ...props
}: Omit<ComponentProps<'details'>, 'summary'> & {
  summary: ReactNode
  variant?: 'plain' | 'activity'
  chevron?: boolean
}) {
  return (
    <details
      data-slot="disclosure"
      data-variant={variant}
      className={cn('ui-disclosure', className)}
      {...props}
    >
      <summary>
        {chevron && <ChevronRight size={14} aria-hidden="true" data-slot="disclosure-chevron" />}
        {summary}
      </summary>
      {children}
    </details>
  )
}

export function DisclosureBody({ className, ...props }: ComponentProps<'div'>) {
  return (
    <div data-slot="disclosure-body" className={cn('ui-disclosure-body', className)} {...props} />
  )
}
