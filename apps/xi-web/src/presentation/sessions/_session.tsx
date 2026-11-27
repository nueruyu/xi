import { Anchor, ArrowUp, ChevronRight, CircleDot, CodeXml, GitPullRequest, MessageSquare, Terminal } from 'lucide-react'
import { useState } from 'react'
import { latestDiffs, useSendMessage, useSession } from '@/application/sessions'
import { Run, type Activity, type Publication } from '@/domain/session'
import { Button } from '@/presentation/ui/button'

function ActivityRow({ event }: { event: Activity }) {
  if (['queued', 'diff', 'diff_unavailable'].includes(event.kind)) return null
  if (event.kind === 'completed' || event.kind === 'text') {
    return <p className="agent-copy">{event.text}</p>
  }
  if (event.kind === 'pull_request') {
    return <a className="result-link" href={event.text.startsWith('https://github.com/') ? event.text : undefined}
      target="_blank" rel="noreferrer">
      <GitPullRequest size={16} /><span>{event.detail || 'Open pull request'}</span><ChevronRight size={14} />
    </a>
  }
  if (event.kind === 'failed' || event.kind === 'interrupted') {
    return <p className="run-error" role="status">{event.text}</p>
  }
  if (event.kind === 'tool_call' || event.kind === 'tool_result') {
    return <details className="activity-row">
      <summary><Terminal size={14} /> {event.kind === 'tool_call' ? 'Running' : 'Result from'} {event.text}</summary>
      {event.detail && <pre>{event.detail}</pre>}
    </details>
  }
  return <div className="activity-row"><CircleDot size={14} /><span>{event.kind === 'commit' || event.kind === 'pushed'
    ? `${event.kind === 'commit' ? 'Commit' : 'Pushed'} ${event.text.slice(0, 12)}`
    : event.text}</span>{event.repository && <code>{event.repository}</code>}</div>
}

export function HomePage() {
  return <div className="welcome">
    <span className="welcome-icon"><CodeXml size={29} /></span>
    <p className="eyebrow">LOCAL CODING WORKSPACE</p>
    <h1>Pick up where you left off.</h1>
    <p className="quiet">Create or open a session to work with an agent in an isolated workspace.</p>
  </div>
}

export function SessionPage({ sessionId }: { sessionId: string }) {
  const query = useSession(sessionId)
  const send = useSendMessage(sessionId)
  const [text, setText] = useState('')
  const [publication, setPublication] = useState<Publication | ''>('')
  const [tab, setTab] = useState<'conversation' | 'changes'>('conversation')

  if (query.isLoading) return <p className="center-status" role="status">Loading session…</p>
  if (query.error || !query.data) return <p className="center-status" role="alert">{query.error?.message ?? 'Session not found.'}</p>
  const { session, events, runs } = query.data
  const active = runs.some(Run.isActive)
  const diffs = latestDiffs(events)
  return <section className="session-page">
    <header className="session-header">
      <span className="eyebrow"><Anchor size={14} /> {session.environmentName}</span>
      <h1>{session.title}</h1>
      <div className="repos">{session.repositories.map((repo) => <code key={repo}>{repo}</code>)}</div>
      <div className="tabs" aria-label="Session views">
        <button type="button" aria-pressed={tab === 'conversation'} onClick={() => setTab('conversation')}><MessageSquare size={15} /> Conversation</button>
        <button type="button" aria-pressed={tab === 'changes'} onClick={() => setTab('changes')}><CodeXml size={16} /> Changes</button>
        {active && <span className="run-flag" role="status"><span /> Working</span>}
      </div>
    </header>
    {tab === 'changes' ? <div className="feed" aria-label="Workspace changes">
      {diffs.size === 0 && <p className="quiet">No workspace changes have been recorded yet.</p>}
      {[...diffs].map(([repository, event]) => <section className="diff panel" key={repository}>
        <h2>{repository}</h2>
        {event.kind === 'diff_unavailable'
          ? <p role="alert">{event.text}</p>
          : event.text ? <pre>{event.text}</pre> : <p className="quiet">No changes.</p>}
      </section>)}
    </div> : <div className="feed" aria-label="Conversation" aria-live="polite">
      {runs.length === 0 && <div className="empty-run">
        <CodeXml size={24} /><h2>What do you want to build?</h2>
        <p className="quiet">The first instruction opens the VM and prepares every repository in this environment.</p>
      </div>}
      {runs.map((run) => <article key={run.id} className="run">
        <div className="user-message"><span>YOU</span><p>{run.prompt}</p></div>
        <div className="agent-message">
          <div className="run-heading"><strong>xi</strong><span className={`status status-${run.status}`}>{run.status}</span></div>
          {events.filter((event) => event.runId === run.id && !(event.kind === 'text'
            && events.some((other) => other.runId === run.id && other.kind === 'completed' && other.text === event.text)))
            .map((event) => <ActivityRow key={event.id} event={event} />)}
        </div>
      </article>)}
    </div>}
    <div className="composer-wrap">
      <form className="composer" onSubmit={(event) => {
        event.preventDefault()
        if (!text.trim()) return
        send.mutate({ text, publication: publication || undefined }, { onSuccess: () => {
          setText('')
          setPublication('')
          setTab('conversation')
        } })
      }}>
        <textarea aria-label="Instruction" placeholder="Give xi an instruction…" rows={3} value={text}
          onChange={(event) => setText(event.target.value)} disabled={session.deleting} />
        <div className="composer-tools">
          <label className="publish-label"><GitPullRequest size={15} /> <select value={publication}
            aria-label="Publishing permission" onChange={(event) => setPublication(event.target.value as Publication | '')}>
            <option value="">Follow instruction</option>
            <option value="none">No push or PR</option>
            <option value="push">Allow push</option>
            <option value="pull_request">Allow push and PR</option>
          </select></label>
          <Button size="icon" type="submit" aria-label="Send instruction" disabled={!text.trim() || send.isPending || session.deleting}>
            <ArrowUp size={19} />
          </Button>
        </div>
        {send.error && <p role="alert">{send.error.message}</p>}
      </form>
      <p className="composer-hint">{active
        ? 'Follow-up instructions are queued until the current run finishes.'
        : 'Changes stay in the session until you request publishing.'}</p>
    </div>
  </section>
}
