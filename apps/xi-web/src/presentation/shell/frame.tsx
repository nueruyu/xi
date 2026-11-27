import { Link, Outlet, useNavigate, useMatchRoute } from '@tanstack/react-router'
import { Boxes, Orbit, GitPullRequest, PanelLeft, Plus, Settings, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useEnvironments } from '@/application/environment'
import { useCreateSession, useSessions } from '@/application/session'
import { Button } from '@/presentation/ui/button'
import { ThemeSelect } from './theme'
import { SessionMenu } from './session-menu'
import { useMobileSidebar } from './mobile-sidebar'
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
  const waitingForApproval = list.data?.filter((session) => session.workState === 'approval') ?? []
  const environments = useEnvironments()
  const create = useCreateSession()
  const matchRoute = useMatchRoute()
  const newSession = useRef<HTMLButtonElement>(null)
  const [creating, setCreating] = useState(false)

  useEffect(() => {
    if (!mobile || !mobileOpen) return
    close.current?.focus()
    const dismiss = (event: KeyboardEvent) => {
      if (event.defaultPrevented || event.key !== 'Escape' ||
          (event.target instanceof Element && event.target.closest('[role="alertdialog"], [role="menu"]'))) return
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
      {mobile && open && <button className="sidebar-backdrop" type="button" tabIndex={-1}
        aria-label="Dismiss sessions sidebar" onClick={closeSidebar} />}
      <aside className="sidebar" id="sessions-sidebar" aria-label="Sessions sidebar">
        <div className="brand">
          <span className="brand-mark"><Orbit size={20} /></span>
          <div><strong>xi</strong><span>WORKBENCH</span></div>
          {mobile && <Button ref={close} className="sidebar-dismiss" variant="ghost" size="icon"
            onClick={closeSidebar} aria-label="Close sessions sidebar"><X size={18} /></Button>}
        </div>
        <Button ref={newSession} className="new-session" onClick={() => setCreating((value) => !value)}>
          <Plus size={16} /> New session
        </Button>
        {creating && (
          <form className="new-form" onSubmit={(event) => {
            event.preventDefault()
            const form = new FormData(event.currentTarget)
            const environmentId = String(form.get('environment') ?? '')
            if (!environmentId) return
            create.mutate({ environmentId, title: String(form.get('title') ?? '') }, {
              onSuccess: (session) => {
                setCreating(false)
                closeSidebar()
                void navigate({ to: '/sessions/$sessionId', params: { sessionId: session.id } })
              },
            })
          }}>
            <label>Environment<select name="environment" required>
              <option value="">Choose an environment</option>
              {environments.data?.map((env) => <option key={env.id} value={env.id}>{env.name}</option>)}
            </select></label>
            <label>Session name<input name="title" maxLength={200} placeholder="New session" /></label>
            <Button size="sm" type="submit" disabled={!environments.data?.length || create.isPending}>Create</Button>
            {!environments.data?.length && <Link to="/environments" onClick={closeSidebar}>Set up an environment first</Link>}
            {create.error && <p role="alert">{create.error.message}</p>}
          </form>
        )}
        <div className="sidebar-section">SESSIONS</div>
        <nav aria-label="Sessions" className="session-list">
          {list.isError && <p role="alert">{list.error.message}</p>}
          {list.data?.length === 0 && <p className="quiet">No sessions yet</p>}
          {list.data?.map((session) => (
            <div className="session-row" key={session.id}>
              <Link to="/sessions/$sessionId" params={{ sessionId: session.id }} className="session-link"
                aria-label={session.title} aria-describedby={session.workState ? `state-${session.id}` : undefined}
                activeProps={{ className: 'active' }} onClick={closeSidebar}>
                <Boxes size={15} />
                <span className="session-link-content">
                  <span>{session.title}</span>
                  {session.workState && <small id={`state-${session.id}`} data-work-state={session.workState}>
                    {workLabels[session.workState]}{session.queuedRuns > 0 && session.workState !== 'queued' ? ` · ${session.queuedRuns} queued` : ''}
                  </small>}
                </span>
              </Link>
              <SessionMenu session={session} fallbackFocus={newSession} onDeleted={(id) => {
                if (matchRoute({ to: '/sessions/$sessionId', params: { sessionId: id } })) {
                  void navigate({ to: '/' })
                }
              }} />
            </div>
          ))}
        </nav>
        <Link className="settings-link" to="/environments" onClick={closeSidebar}><Settings size={16} /> Environments</Link>
      </aside>
      <main className="main" inert={mobile && open}>
        <div className="topbar">
          <Button ref={toggle} variant="ghost" size="icon-sm" aria-controls="sessions-sidebar"
            aria-expanded={open} onClick={mobile ? () => setMobileOpen(true) : sidebar.toggle}
            aria-label="Toggle sessions sidebar">
            <PanelLeft size={17} />
          </Button>
          <span className="workspace-label">Workspace</span>
          {waitingForApproval[0] && <Link className="approval-shortcut" to="/sessions/$sessionId"
            params={{ sessionId: waitingForApproval[0].id }} aria-label={`Open ${waitingForApproval[0].title}, waiting for approval`}>
            <GitPullRequest size={14} /> {waitingForApproval.length} awaiting approval
          </Link>}
          <ThemeSelect />
          {import.meta.env.MODE === 'mock' && <span className="mock-badge">MOCK</span>}
        </div>
        <Outlet />
      </main>
    </div>
  )
}
