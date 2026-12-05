import { Link, Outlet, useNavigate, useMatchRoute } from '@tanstack/react-router'
import { FolderClosed, Orbit, GitPullRequest, PanelLeft, Settings, X } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import type { SessionListItem as SessionSummary } from '@/domain/session'
import { useSessions } from '@/application/queries'
import {
  Button,
  Notice,
  WorkspaceLayout,
  WorkspaceBrand,
  NavigationHeader,
  NavigationList,
  NavigationGroup,
  NavigationFooter,
  NavigationLink,
  WorkspaceToolbar,
  WorkspaceBadge,
} from 'coding-agent-ui'
import { FindSession } from './find-session'
import { NewSession } from './new-session'
import { ThemeSelect } from './theme'
import { SessionsSidebar } from './sessions-sidebar'
import { SessionListItem } from './session-list-item'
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

  function toggleDesktopSidebar() {
    sidebar.toggle()
    requestAnimationFrame(() => (open ? toggle : close).current?.focus())
  }

  return (
    <WorkspaceLayout
      open={open}
      mobile={mobile}
      onDismiss={closeSidebar}
      dismissLabel="Dismiss sessions sidebar"
      sidebar={
        <SessionsSidebar mobile={mobile}>
          <WorkspaceBrand
            icon={<Orbit size={20} />}
            title="xi"
            action={
              <Button
                ref={close}
                variant="ghost"
                size="icon"
                onClick={mobile ? closeSidebar : toggleDesktopSidebar}
                aria-controls="sessions-sidebar"
                aria-expanded={open}
                aria-label="Close sessions sidebar"
              >
                {mobile ? <X size={18} /> : <PanelLeft size={17} />}
              </Button>
            }
          />
          <NewSession
            trigger={newSession}
            onSetup={closeSidebar}
            onCreated={(id) => {
              closeSidebar()
              void navigate({ to: '/sessions/$sessionId', params: { sessionId: id } })
            }}
          />
          <NavigationHeader title="Sessions">
            <FindSession
              sessions={list}
              onChoose={(id) => {
                closeSidebar()
                void navigate({ to: '/sessions/$sessionId', params: { sessionId: id } })
              }}
            />
          </NavigationHeader>
          <NavigationList label="Sessions">
            {list.isError && <Notice tone="error">{list.error.message}</Notice>}
            {list.data?.length === 0 && <Notice tone="muted">No sessions yet</Notice>}
            {Array.from(environments, ([id, sessions]) => (
              <NavigationGroup
                key={id}
                title={sessions[0].environmentName}
                icon={<FolderClosed size={14} />}
              >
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
              </NavigationGroup>
            ))}
          </NavigationList>
          <NavigationFooter>
            <NavigationLink link={<Link to="/environments" onClick={closeSidebar} />}>
              <Settings size={16} /> Environments
            </NavigationLink>
            <ThemeSelect />
            {import.meta.env.MODE === 'mock' && <WorkspaceBadge>MOCK</WorkspaceBadge>}
          </NavigationFooter>
        </SessionsSidebar>
      }
      toolbar={
        <WorkspaceToolbar contentRef={setToolbar}>
          {!open && (
            <Button
              ref={toggle}
              variant="ghost"
              size="icon-sm"
              aria-controls="sessions-sidebar"
              aria-expanded={false}
              onClick={mobile ? () => setMobileOpen(true) : toggleDesktopSidebar}
              aria-label="Toggle sessions sidebar"
            >
              <PanelLeft size={17} />
            </Button>
          )}

          {!open && waitingForApproval[0] && (
            <NavigationLink
              tone="warning"
              link={
                <Link
                  to="/sessions/$sessionId"
                  params={{ sessionId: waitingForApproval[0].id }}
                  aria-label={`Open ${waitingForApproval[0].title}, waiting for approval`}
                />
              }
            >
              <GitPullRequest size={14} /> {waitingForApproval.length}
            </NavigationLink>
          )}
        </WorkspaceToolbar>
      }
    >
      <ToolbarContext.Provider value={toolbar}>
        <Outlet />
      </ToolbarContext.Provider>
    </WorkspaceLayout>
  )
}
