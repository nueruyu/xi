import type { ComponentProps, ReactNode } from 'react'
import { cn } from './cn.js'

export function Panel({
  className,
  variant = 'default',
  ...props
}: ComponentProps<'div'> & { variant?: 'default' | 'muted' | 'warning' | 'plain' }) {
  return (
    <div
      data-slot="panel"
      data-variant={variant}
      className={cn('ui-panel', className)}
      {...props}
    />
  )
}

export function EmptyState({
  icon,
  title,
  children,
  className,
}: {
  icon?: ReactNode
  title: string
  children?: ReactNode
  className?: string
}) {
  return (
    <div className={cn('grid justify-items-center gap-2 py-8 text-center', className)}>
      {icon}
      <h2 className="text-base font-semibold">{title}</h2>
      {children && <p className="text-muted-foreground">{children}</p>}
    </div>
  )
}

export function DescriptionList({ className, ...props }: ComponentProps<'dl'>) {
  return <dl className={cn('ui-description-list', className)} {...props} />
}

export function DescriptionItem({ label, children }: { label: ReactNode; children: ReactNode }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  )
}
