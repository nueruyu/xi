import type { ControlProps } from '../foundation/index.js'
import type { ComponentProps, ReactNode } from 'react'

export function Panel({
  variant = 'default',
  ...props
}: ControlProps<ComponentProps<'div'>> & { variant?: 'default' | 'muted' | 'warning' | 'plain' }) {
  return <div data-slot="panel" data-variant={variant} className="ui-panel" {...props} />
}

export function EmptyState({
  icon,
  title,
  children,
}: {
  icon?: ReactNode
  title: string
  children?: ReactNode
}) {
  return (
    <div data-slot="empty-state" className="grid justify-items-center gap-2 py-8 text-center">
      {icon}
      <h2 className="text-base font-semibold">{title}</h2>
      {children && <p className="text-muted-foreground">{children}</p>}
    </div>
  )
}

export function DescriptionList({
  variant = 'default',
  ...props
}: ControlProps<ComponentProps<'dl'>> & { variant?: 'default' | 'metadata' }) {
  return <dl data-variant={variant} className="ui-description-list" {...props} />
}

export function DescriptionItem({ label, children }: { label: ReactNode; children: ReactNode }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  )
}
