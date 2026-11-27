import { Link, Outlet, useNavigate, useMatchRoute } from '@tanstack/react-router'
import { Boxes, Command, PanelLeft, Plus, Settings } from 'lucide-react'
import { useRef, useState } from 'react'
import { useEnvironments } from '@/application/environments'
import { useCreateSession, useSessions } from '@/application/sessions'
import { Button } from '@/presentation/ui/button'
import { SessionMenu } from './_session-menu'
import { useSidebar } from './_sidebar-state'

export function Frame() {
  const navigate = useNavigate()
  const sidebar = useSidebar()
  const list = useSessions()
  const environments = useEnvironments()
  const create = useCreateSession()
  const matchRoute = useMatchRoute()
  const newSession = useRef<HTMLButtonElement>(null)
  const [creating, setCreating] = useState(false)

  return (
    <div className={sidebar.open ? 'frame' : 'frame sidebar-closed'}>
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark"><Command size={18} /></span>
          <div><strong>xi</strong><span>WORKBENCH</span></div>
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
                void navigate({ to: '/sessions/$sessionId', params: { sessionId: session.id } })
              },
            })
          }}>
            <label>Environment<select name="environment" required>
              <option value="">Choose an environment</option>
              {environments.data?.map((env) => <option key={env.id} value={env.id}>{env.name}</option>)}
            </select></label>
            <label>Session name<input name="title" placeholder="New session" /></label>
            <Button size="sm" type="submit" disabled={!environments.data?.length || create.isPending}>Create</Button>
            {!environments.data?.length && <Link to="/environments">Set up an environment first</Link>}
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
                activeProps={{ className: 'active' }}>
                <Boxes size={15} /><span>{session.title}</span>
              </Link>
              <SessionMenu session={session} fallbackFocus={newSession} onDeleted={(id) => {
                if (matchRoute({ to: '/sessions/$sessionId', params: { sessionId: id } })) {
                  void navigate({ to: '/' })
                }
              }} />
            </div>
          ))}
        </nav>
        <Link className="settings-link" to="/environments"><Settings size={16} /> Environments</Link>
      </aside>
      <main className="main">
        <div className="topbar">
          <Button variant="ghost" size="icon-sm" onClick={sidebar.toggle} aria-label="Toggle sessions sidebar">
            <PanelLeft size={17} />
          </Button>
          <span>Workspace</span>
          {import.meta.env.MODE === 'mock' && <span className="mock-badge">MOCK</span>}
        </div>
        <Outlet />
      </main>
    </div>
  )
}
