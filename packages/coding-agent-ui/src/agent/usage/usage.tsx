import type { ComponentProps, ReactNode } from 'react'
import { Disclosure } from '../../ui/content/index.js'
import { DescriptionList, DescriptionItem, Panel } from '../../ui/content/index.js'

export function UsageDisclosure({
  summary,
  children,
  ...foldout
}: Pick<ComponentProps<'details'>, 'open' | 'onToggle'> & {
  summary: string
  children: ReactNode
}) {
  return (
    <Disclosure data-slot="model-usage" summary={summary} {...foldout}>
      {children}
    </Disclosure>
  )
}

export function UsagePanel({
  label,
  costTitle,
  cost,
  children,
}: {
  label: string
  costTitle: string
  cost: string
  children: ReactNode
}) {
  return (
    <section className="session-usage" aria-label={label}>
      <Panel variant="muted" data-slot="session-cost">
        <h2>{costTitle}</h2>
        <strong>{cost}</strong>
      </Panel>
      {children}
    </section>
  )
}

export function UsageMetrics({
  title,
  rows,
  children,
}: {
  title?: string
  rows?: readonly (readonly [string, ReactNode])[]
  children?: ReactNode
}) {
  return (
    <div>
      {title && <strong>{title}</strong>}
      {rows && (
        <DescriptionList>
          {rows.map(([label, value]) => (
            <DescriptionItem key={label} label={label}>
              {value}
            </DescriptionItem>
          ))}
        </DescriptionList>
      )}
      {children}
    </div>
  )
}
