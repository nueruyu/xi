import type { ReactNode } from 'react'
import { ChevronRight } from 'lucide-react'
import { Container, Grid } from '../layout/index.js'

export function SettingsPage({
  title,
  description,
  actions,
  children,
}: {
  title: string
  description?: string
  actions?: ReactNode
  children: ReactNode
}) {
  return (
    <Container data-slot="settings-page">
      <header className="environment-header">
        <div>
          <h1>{title}</h1>
          {description && <p className="quiet">{description}</p>}
        </div>
        {actions}
      </header>
      {children}
    </Container>
  )
}

export function ResourceList({ children }: { children: ReactNode }) {
  return (
    <Grid gap="sm" data-slot="environment-list">
      {children}
    </Grid>
  )
}

export function ResourceListItem({
  icon,
  title,
  description,
  detail,
  onOpen,
}: {
  icon?: ReactNode
  title: string
  description?: ReactNode
  detail?: string
  onOpen: (trigger: HTMLButtonElement) => void
}) {
  return (
    <button
      type="button"
      className="ui-interactive-surface"
      aria-haspopup="dialog"
      onClick={(event) => onOpen(event.currentTarget)}
    >
      {icon}
      <span>
        <strong>{title}</strong>
        {description && <small>{description}</small>}
      </span>
      {detail && <code>{detail}</code>}
      <ChevronRight aria-hidden="true" size={15} />
    </button>
  )
}

export function SettingsSection({
  title,
  icon,
  actions,
  children,
}: {
  title: string
  icon?: ReactNode
  actions?: ReactNode
  children: ReactNode
}) {
  return (
    <section className="session-environment">
      <header data-slot="settings-heading">
        <h2>
          {icon}
          {title}
        </h2>
        {actions}
      </header>
      {children}
    </section>
  )
}
