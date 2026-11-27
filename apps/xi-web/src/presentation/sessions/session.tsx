import { Anchor, ChevronRight, CircleDot, CodeXml, GitPullRequest, MessageSquare, Square, Terminal } from 'lucide-react'
import { useState } from 'react'
import { latestDiffs, usePublicationApprovals, useSendFollowUp, useSendMessage, useSession, useStopRun } from '@/application/sessions'
import { Run, type Activity } from '@/domain/run'
import { Button } from '@/presentation/ui/button'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/presentation/ui/tabs'
import { PublicationApprovals } from './publication-approvals'

function ActivityRow({ event }: { event: Activity }) {
  if (['queued', 'diff', 'diff_unavailable', 'follow_up_delivered'].includes(event.kind)) return null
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
  const followUp = useSendFollowUp(sessionId)
  const stop = useStopRun(sessionId)
  const [text, setText] = useState('')
  const [tab, setTab] = useState<'conversation' | 'changes'>('conversation')
  const approvals = usePublicationApprovals(sessionId, query.data?.runs.some(Run.isActive) ?? false)

  if (query.isLoading) return <p className="center-status" role="status">Loading session…</p>
  if (query.error || !query.data) return <p className="center-status" role="alert">{query.error?.message ?? 'Session not found.'}</p>
  const { session, events, runs } = query.data
  const active = runs.some(Run.isActive)
  const current = runs.find((run) => run.status === 'running' || run.status === 'stopping')
  const stopping = current?.status === 'stopping' || stop.isPending
  const sending = send.isPending || followUp.isPending
  const pending = approvals.query.data?.pending.filter((proposal) => !stopping && proposal.runId === current?.id) ?? []
  const diffs = latestDiffs(events)
  return <Tabs render={<section />} className="session-page" value={tab} onValueChange={(view) => {
    if (view === 'conversation' || view === 'changes') setTab(view)
  }}>
    <header className="session-header">
      <span className="eyebrow"><Anchor size={14} /> {session.environmentName}</span>
      <h1>{session.title}</h1>
      <div className="repos">{session.repositories.map((repo) => <code key={repo}>{repo}</code>)}</div>
      <div className="session-view-bar">
        <TabsList variant="line" activateOnFocus aria-label="Session views">
          <TabsTrigger value="conversation"><MessageSquare size={15} /> Conversation</TabsTrigger>
          <TabsTrigger value="changes"><CodeXml size={16} /> Changes</TabsTrigger>
        </TabsList>
        <div className="run-controls">
          {active && <span className="run-flag" role="status"><span /> {stopping ? 'Stopping…' : pending.length ? 'Waiting for approval' : current ? 'Working' : 'Queued'}</span>}
          {current && <Button type="button" variant="outline" size="sm" disabled={stopping}
            onClick={() => stop.mutate(current.id)}><Square size={13} /> Stop run</Button>}
        </div>
      </div>
      {stop.error && <p role="alert">{stop.error.message}</p>}
    </header>
    <TabsContent value="changes" className="feed">
      {diffs.size === 0 && <p className="quiet">No workspace changes have been recorded yet.</p>}
      {[...diffs].map(([repository, event]) => <section className="diff panel" key={repository}>
        <h2>{repository}</h2>
        {event.kind === 'diff_unavailable'
          ? <p role="alert">{event.text}</p>
          : event.text ? <pre>{event.text}</pre> : <p className="quiet">No changes.</p>}
      </section>)}
    </TabsContent>
    <TabsContent value="conversation" className="feed" aria-live="polite">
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
            .map((event) => {
              if (event.kind !== 'follow_up_accepted') return <ActivityRow key={event.id} event={event} />
              const instruction = run.followUps.find((item) => item.id === event.detail)
              if (!instruction) return null
              return <div key={event.id} className="user-message follow-up">
                <span>YOU · {instruction.delivered ? 'Delivered' : Run.isActive(run) ? 'Awaiting delivery' : 'Not delivered'}</span>
                <p>{instruction.prompt}</p>
              </div>
            })}
        </div>
      </article>)}
    </TabsContent>
    <div className="composer-wrap">
      <PublicationApprovals pending={pending} grants={approvals.query.data?.grants ?? []}
        busy={approvals.decide.isPending || approvals.revoke.isPending}
        error={approvals.decide.error?.message ?? approvals.revoke.error?.message ?? (active ? approvals.query.error?.message : undefined)}
        onDecide={(approvalId, decision) => approvals.decide.mutate({ approvalId, decision })}
        onRevoke={(scope) => approvals.revoke.mutate(scope)} />
      <form className="composer" onSubmit={(event) => {
        event.preventDefault()
        if (!text.trim() || sending) return
        followUp.reset()
        send.mutate(text, { onSuccess: () => {
          setText((draft) => draft === text ? '' : draft)
          setTab('conversation')
        } })
      }}>
        <textarea aria-label="Instruction" placeholder="Give xi an instruction…" rows={3} value={text}
          onChange={(event) => setText(event.target.value)} disabled={session.deleting} />
        <div className="composer-tools">
          <div className="composer-actions">
            <Button size="sm" variant={current && !stopping ? 'outline' : 'default'} type="submit"
              disabled={!text.trim() || sending || session.deleting}>
              {active ? 'Queue next run' : 'Send instruction'}
            </Button>
            {current && !stopping && <Button size="sm" type="button"
              disabled={!text.trim() || sending || session.deleting} onClick={() => {
                send.reset()
                followUp.mutate({ runId: current.id, text }, { onSuccess: () => {
                  setText((draft) => draft === text ? '' : draft)
                  setTab('conversation')
                } })
              }}>Add to current run</Button>}
          </div>
        </div>
        {(send.error || followUp.error) && <p role="alert">{(send.error || followUp.error)?.message}</p>}
      </form>
      <p className="composer-hint">{current && !stopping
        ? 'Live instructions go to the current run at the next model call.'
        : active ? 'Queued runs start after the current run ends.' : 'xi asks before writing to GitHub.'}</p>
    </div>
  </Tabs>
}
