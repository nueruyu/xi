import type { ReactNode } from 'react'
import { ChevronRight } from 'lucide-react'
import { Button } from './button.js'
import { Container, Grid, Stack } from './layout.js'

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
    <Container className="settings-page">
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
    <Grid gap="sm" className="environment-list">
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
    <button type="button" aria-haspopup="dialog" onClick={(event) => onOpen(event.currentTarget)}>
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

export function SettingsSections({ children }: { children: ReactNode }) {
  return <Stack className="session-settings">{children}</Stack>
}

export function SettingsSection({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="session-environment">
      <h2>{title}</h2>
      {children}
    </section>
  )
}

export function FormSection({ children }: { children: ReactNode }) {
  return <Stack gap="sm">{children}</Stack>
}

export function DiscardDraftButton(
  props: Omit<React.ComponentProps<typeof Button>, 'className' | 'style' | 'variant'>,
) {
  return <Button className="discard-draft" variant="ghost" {...props} />
}
