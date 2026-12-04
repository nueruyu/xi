import { Link, Outlet, useNavigate, useMatchRoute } from '@tanstack/react-router'
import { Orbit, GitPullRequest, PanelLeft, Settings, X } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import type { SessionListItem as SessionSummary } from '@/domain/session'
import { useSessions } from '@/application/queries'
import { Button, Notice, Row } from 'coding-agent-ui'
import { FindSession } from './find-session'
import { NewSession } from './new-session'
import { ThemeSelect } from './theme'
import { SessionsSidebar } from './sessions-sidebar'
import { SessionListItem } from './session-list-item'
import { SessionGroup } from './session-group'
import { WorkspaceLayout } from './workspace-layout'
import { useMobileSidebar } from './mobile-sidebar'
import { ToolbarContext } from './workspace-toolbar'
import { useSidebar } from './sidebar-state'

export function Frame() {
  const navigate = useNavigate()
  const sidebar = useSidebar()
  const mobile = useMobileSidebar()
  const [mobileOpen, setMobileOpen] = useState(false)
  const open = mobile ? mobileOpen : sidebar.open
  const toggle = useRef<HTMLButtonElement>(null)
  const close = useRef<HTMLButtonElement>(null)
  const list = useSessions()
  const environments = useMemo(() => {
    const groups = new Map<string, SessionSummary[]>()
    for (const session of list.data ?? []) {
      const group = groups.get(session.environmentId)
      if (group) group.push(session)
      else groups.set(session.environmentId, [session])
    }
    return groups
  }, [list.data])
  const matchRoute = useMatchRoute()
  const current = matchRoute({ to: '/sessions/$sessionId' })
  const waitingForApproval =
    list.data?.filter(
      (session) =>
        session.workState === 'approval' && (!current || current.sessionId !== session.id),
    ) ?? []
  const [toolbar, setToolbar] = useState<HTMLDivElement | null>(null)
  const newSession = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    if (!mobile || !mobileOpen) return
    close.current?.focus()
    const dismiss = (event: KeyboardEvent) => {
      if (
        event.defaultPrevented ||
        event.key !== 'Escape' ||
        (event.target instanceof Element &&
          event.target.closest(
            '[role="alertdialog"], [role="dialog"], [role="menu"], [role="listbox"]',
          ))
      )
        return
      setMobileOpen(false)
      requestAnimationFrame(() => toggle.current?.focus())
    }
    window.addEventListener('keydown', dismiss)
    return () => window.removeEventListener('keydown', dismiss)
  }, [mobile, mobileOpen])

  function closeSidebar() {
    if (!mobile) return
    setMobileOpen(false)
    requestAnimationFrame(() => toggle.current?.focus())
  }

  return (
    <WorkspaceLayout
      open={open}
      mobile={mobile}
      onDismiss={closeSidebar}
      sidebar={
        <SessionsSidebar mobile={mobile}>
          <div className="brand">
            <span className="brand-mark">
              <Orbit size={20} />
            </span>
            <strong>xi</strong>
            {mobile && (
              <Button
                ref={close}
                className="sidebar-dismiss"
                variant="ghost"
                size="icon"
                onClick={closeSidebar}
                aria-label="Close sessions sidebar"
              >
                <X size={18} />
              </Button>
            )}
          </div>
          <NewSession
            trigger={newSession}
            onSetup={closeSidebar}
            onCreated={(id) => {
              closeSidebar()
              void navigate({ to: '/sessions/$sessionId', params: { sessionId: id } })
            }}
          />
          <Row justify="between" className="sidebar-section">
            <span>Sessions</span>{' '}
            <FindSession
              sessions={list}
              onChoose={(id) => {
                closeSidebar()
                void navigate({ to: '/sessions/$sessionId', params: { sessionId: id } })
              }}
            />
          </Row>
          <nav aria-label="Sessions" className="session-list">
            {list.isError && <Notice tone="error">{list.error.message}</Notice>}
            {list.data?.length === 0 && <Notice tone="muted">No sessions yet</Notice>}
            {Array.from(environments, ([id, sessions]) => (
              <SessionGroup key={id} name={sessions[0].environmentName}>
                {sessions.map((session) => (
                  <SessionListItem
                    key={session.id}
                    session={session}
                    fallbackFocus={newSession}
                    onOpen={closeSidebar}
                    onDeleted={(id) => {
                      if (matchRoute({ to: '/sessions/$sessionId', params: { sessionId: id } })) {
                        void navigate({ to: '/' })
                      }
                    }}
                  />
                ))}
              </SessionGroup>
            ))}
          </nav>
          <Row className="sidebar-footer">
            <Link
              className="settings-link"
              activeProps={{ className: 'active', 'aria-current': 'page' }}
              to="/environments"
              onClick={closeSidebar}
            >
              <Settings size={16} /> Environments
            </Link>
            <ThemeSelect />
            {import.meta.env.MODE === 'mock' && <span className="mock-badge">MOCK</span>}
          </Row>
        </SessionsSidebar>
      }
      toolbar={
        <Row className="topbar">
          <Button
            ref={toggle}
            variant="ghost"
            size="icon-sm"
            aria-controls="sessions-sidebar"
            aria-expanded={open}
            onClick={mobile ? () => setMobileOpen(true) : sidebar.toggle}
            aria-label="Toggle sessions sidebar"
          >
            <PanelLeft size={17} />
          </Button>

          {!open && waitingForApproval[0] && (
            <Link
              className="approval-shortcut"
              to="/sessions/$sessionId"
              params={{ sessionId: waitingForApproval[0].id }}
              aria-label={`Open ${waitingForApproval[0].title}, waiting for approval`}
            >
              <GitPullRequest size={14} /> {waitingForApproval.length}
            </Link>
          )}
          <div className="toolbar-slot" ref={setToolbar} />
        </Row>
      }
    >
      <ToolbarContext.Provider value={toolbar}>
        <Outlet />
      </ToolbarContext.Provider>
    </WorkspaceLayout>
  )
}
