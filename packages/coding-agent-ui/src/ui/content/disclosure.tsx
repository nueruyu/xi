import type { ControlProps } from '../foundation/index.js'
import type { ComponentProps, ReactNode } from 'react'
import { ChevronRight } from 'lucide-react'

export function Disclosure({
  summary,
  children,
  variant = 'plain',
  chevron = true,
  ...props
}: Omit<ControlProps<ComponentProps<'details'>>, 'summary'> & {
  summary: ReactNode
  variant?: 'plain' | 'activity' | 'settings'
  chevron?: boolean
}) {
  return (
    <details data-slot="disclosure" data-variant={variant} className="ui-disclosure" {...props}>
      <summary>
        {chevron && <ChevronRight size={14} aria-hidden="true" data-slot="disclosure-chevron" />}
        {summary}
      </summary>
      {children}
    </details>
  )
}

export function DisclosureBody({ ...props }: ControlProps<ComponentProps<'div'>>) {
  return <div data-slot="disclosure-body" className="ui-disclosure-body" {...props} />
}
