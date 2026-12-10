import { cloneElement, type ReactElement, type ReactNode, type Ref } from 'react'
import { Row } from '../layout/index.js'

export function WorkspaceLayout({
  open,
  mobile,
  onDismiss,
  dismissLabel,
  sidebar,
  toolbar,
  children,
}: {
  open: boolean
  mobile: boolean
  onDismiss: () => void
  dismissLabel: string
  sidebar: ReactNode
  toolbar: ReactNode
  children: ReactNode
}) {
  return (
    <div className={open ? 'frame' : 'frame sidebar-closed'}>
      {mobile && open && (
        <button
          className="sidebar-backdrop"
          type="button"
          tabIndex={-1}
          aria-label={dismissLabel}
          onClick={onDismiss}
        />
      )}
      {sidebar}
      <main className="main" inert={mobile && open}>
        {toolbar}
        {children}
      </main>
    </div>
  )
}

export function WorkspaceSidebar({
  mobile,
  width,
  children,
  resize,
  ...props
}: {
  mobile: boolean
  width: number
  children: ReactNode
  resize?: ReactNode
  id: string
  'aria-label': string
}) {
  return (
    <aside className="sidebar" style={{ width: mobile ? undefined : width }} {...props}>
      {children}
      {!mobile && resize}
    </aside>
  )
}

export function WorkspaceBrand({
  icon,
  title,
  action,
}: {
  icon: ReactNode
  title: string
  action?: ReactNode
}) {
  return (
    <div className="brand">
      <span className="brand-mark">{icon}</span>
      <strong>{title}</strong>
      {action}
    </div>
  )
}

export function NavigationHeader({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Row justify="between" data-slot="sidebar-section">
      <span>{title}</span>
      {children}
    </Row>
  )
}

export function NavigationList({ children, label }: { children: ReactNode; label: string }) {
  return (
    <nav aria-label={label} className="session-list">
      {children}
    </nav>
  )
}

export function NavigationGroup({
  title,
  icon,
  children,
}: {
  title: string
  icon?: ReactNode
  children: ReactNode
}) {
  return (
    <section className="session-group">
      <h2 title={title}>
        {icon}
        {title}
      </h2>
      {children}
    </section>
  )
}

type LinkElement = ReactElement<{ className?: string; children?: ReactNode }>

export function NavigationItem({
  link,
  title,
  titleIndicator,
  description,
  descriptionId,
  warning,
  actions,
}: {
  link: LinkElement
  title: string
  titleIndicator?: ReactNode
  description?: ReactNode
  descriptionId?: string
  warning?: boolean
  actions?: ReactNode
}) {
  return (
    <Row data-slot="session-row" gap="none">
      {cloneElement(link, {
        className: 'session-link',
        children: (
          <span className="session-link-content">
            <span className="session-link-title">
              <span>{title}</span>
              {titleIndicator}
            </span>
            {description && (
              <small id={descriptionId} data-work-state={warning ? 'approval' : undefined}>
                {description}
              </small>
            )}
          </span>
        ),
      })}
      {actions}
    </Row>
  )
}

export function NavigationLink({
  link,
  children,
  tone = 'default',
}: {
  link: LinkElement
  children: ReactNode
  tone?: 'default' | 'warning'
}) {
  return cloneElement(link, {
    className: tone === 'warning' ? 'approval-shortcut' : 'settings-link',
    children,
  })
}

export function NavigationFooter({ children }: { children: ReactNode }) {
  return <Row data-slot="sidebar-footer">{children}</Row>
}

export function WorkspaceToolbar({
  children,
  contentRef,
}: {
  children: ReactNode
  contentRef?: Ref<HTMLDivElement>
}) {
  return (
    <Row data-slot="topbar">
      {children}
      <div className="toolbar-slot" ref={contentRef} />
    </Row>
  )
}

export function WorkspaceBadge({ children }: { children: ReactNode }) {
  return <span className="mock-badge">{children}</span>
}

export function WelcomeView({
  icon,
  eyebrow,
  title,
  children,
}: {
  icon: ReactNode
  eyebrow?: string
  title: string
  children: ReactNode
}) {
  return (
    <div className="welcome">
      <span className="welcome-icon">{icon}</span>
      {eyebrow && <p className="eyebrow">{eyebrow}</p>}
      <h1>{title}</h1>
      <p className="quiet">{children}</p>
    </div>
  )
}
