import { Link, Outlet, useNavigate, useMatchRoute } from '@tanstack/react-router'
import { FolderClosed, SquareTerminal, GitPullRequest, PanelLeft, Settings, X } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import type { SessionListItem } from '@/domain/session'
import { useSessions } from '@/application/session'
import { Button } from 'coding-agent-ui'
import { FindSession } from './find-session'
import { NewSession } from './new-session'
import { ThemeSelect } from './theme'
import { SessionsSidebar } from './sessions-sidebar'
import { SessionMenu } from './session-menu'
import { useMobileSidebar } from './mobile-sidebar'
import { ToolbarContext } from './workspace-toolbar'
import { useSidebar } from './sidebar-state'

const workLabels = {
  approval: 'Approval needed',
  running: 'Working',
  stopping: 'Stopping',
  queued: 'Queued',
}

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
    const groups = new Map<string, SessionListItem[]>()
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
    <div className={open ? 'frame' : 'frame sidebar-closed'}>
      {mobile && open && (
        <button
          className="sidebar-backdrop"
          type="button"
          tabIndex={-1}
          aria-label="Dismiss sessions sidebar"
          onClick={closeSidebar}
        />
      )}
      <SessionsSidebar mobile={mobile}>
        <div className="brand">
          <span className="brand-mark">
            <SquareTerminal size={20} />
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
        <div className="sidebar-section">
          <span>Sessions</span>{' '}
          <FindSession
            sessions={list}
            onChoose={(id) => {
              closeSidebar()
              void navigate({ to: '/sessions/$sessionId', params: { sessionId: id } })
            }}
          />
        </div>
        <nav aria-label="Sessions" className="session-list">
          {list.isError && <p role="alert">{list.error.message}</p>}
          {list.data?.length === 0 && <p className="quiet">No sessions yet</p>}
          {Array.from(environments, ([id, sessions]) => (
            <section className="session-group" key={id}>
              <h2 title={sessions[0].environmentName}>
                <FolderClosed size={14} />
                {sessions[0].environmentName}
              </h2>
              {sessions.map((session) => (
                <div className="session-row" key={session.id}>
                  <Link
                    to="/sessions/$sessionId"
                    params={{ sessionId: session.id }}
                    className="session-link"
                    title={session.title}
                    aria-label={session.title}
                    aria-describedby={session.workState ? `state-${session.id}` : undefined}
                    activeProps={{ className: 'active' }}
                    onClick={closeSidebar}
                  >
                    <span className="session-link-content">
                      <span>{session.title}</span>
                      {session.workState && (
                        <small id={`state-${session.id}`} data-work-state={session.workState}>
                          {workLabels[session.workState]}
                          {session.queuedRuns > 0 && session.workState !== 'queued'
                            ? ` · ${session.queuedRuns} queued`
                            : ''}
                        </small>
                      )}
                    </span>
                  </Link>
                  <SessionMenu
                    session={session}
                    fallbackFocus={newSession}
                    onDeleted={(id) => {
                      if (matchRoute({ to: '/sessions/$sessionId', params: { sessionId: id } })) {
                        void navigate({ to: '/' })
                      }
                    }}
                  />
                </div>
              ))}
            </section>
          ))}
        </nav>
        <div className="sidebar-footer">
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
        </div>
      </SessionsSidebar>
      <main className="main" inert={mobile && open}>
        <div className="topbar">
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
        </div>
        <ToolbarContext.Provider value={toolbar}>
          <Outlet />
        </ToolbarContext.Provider>
      </main>
    </div>
  )
}
