import { Layers2, ChevronRight, CircleDot, CodeXml, GitPullRequest, MessageSquare, Square, Terminal } from 'lucide-react'
import { useLayoutEffect, useMemo, useRef, useState } from 'react'
import { UnconfirmedDelivery, activityByRun, reviewChanges, useCancelQueuedRun, useSessionDraft, usePublicationApprovals, useSendFollowUp, useSendMessage, useSession, useLoadRunTools, useMessageBodies, useSessionPatch, useStopRun, type TranscriptEntry } from '@/application/session'
import { Run, type Activity, type InstructionText, type MessageRef, type RunStatus } from '@/domain/run'
import { CopyButton } from '@/presentation/ui/copy-button'
import { Button } from '@/presentation/ui/button'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/presentation/ui/select'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/presentation/ui/tabs'
import { revealMessageMatch } from './message-match'
import { MessageMarkdown } from './message-markdown'
import { FindMessage } from './find-message'
import { FileDiffs } from './file-diffs'
import { DeferredToolDetail, ToolStep, formatToolDetail } from './tool-step'
import { SessionPolicyEditor } from './session-policy-editor'
import { PublicationApprovals } from './publication-approvals'

const historyPageSize = 50

function DeferredPatch({ sessionId, eventId }: { sessionId: string; eventId: number }) {
  const query = useSessionPatch(sessionId, eventId)
  if (query.isError) return <div><p role="alert">{query.error.message}</p>
    <Button size="sm" variant="outline" onClick={() => void query.refetch()}>Retry patch</Button></div>
  if (query.data === undefined) return <p role="status">Loading patch…</p>
  return query.data ? <FileDiffs patch={query.data} /> : <p className="quiet">No changes.</p>
}

function StandaloneTool({ sessionId, event }: { sessionId: string; event: TranscriptEntry }) {
  const [open, setOpen] = useState(false)
  const label = `${event.kind === 'tool_call' ? 'Tool call' : 'Tool result'} · ${event.text}`
  if (!event.detail && !event.detailDeferred) return <div className="activity-row"><Terminal size={14} />{label}</div>
  return <details className="activity-row" onToggle={e => setOpen(e.currentTarget.open)}>
    <summary><ChevronRight size={14} className="activity-chevron" /><Terminal size={14} />{label}</summary>
    {open && (event.detailDeferred ? <DeferredToolDetail sessionId={sessionId} eventId={event.id} input={event.kind === 'tool_call'} />
      : <pre tabIndex={0}>{event.detail && formatToolDetail(event.detail)}</pre>)}
  </details>
}

function ToolHistoryButton({ sessionId, marker, expanded, change }: {
  sessionId: string; marker: Activity; expanded: boolean; change: (events?: readonly Activity[]) => void
}) {
  const load = useLoadRunTools(sessionId, marker)
  return <>
    <Button type="button" size="xs" variant="ghost" aria-expanded={expanded} aria-disabled={load.isPending}
      onClick={() => {
        if (expanded) change()
        else if (!load.isPending) load.mutate(undefined, { onSuccess: change })
      }}>
      {expanded ? 'Hide tool activity' : load.isPending ? 'Loading tool activity…' : 'Show tool activity (' + marker.text + ')'}
    </Button>
    {load.error && <small role="alert">{load.error.message}</small>}
  </>
}

function InstructionBody({ input, copyLabel, requestMessage }: {
  input: InstructionText; copyLabel: string; requestMessage: (id: MessageRef) => void
}) {
  if (!input.promptRef) return <><CopyButton label={copyLabel} text={input.prompt} /><MessageMarkdown text={input.prompt} /></>
  const ref = input.promptRef
  return <><p className="quiet">{input.prompt}…</p>
    <Button size="xs" type="button" variant="ghost" onClick={click => {
      click.currentTarget.parentElement?.focus({ preventScroll: true })
      requestMessage(ref)
    }}>Load full instruction</Button></>
}

function ActivityRow({ sessionId, event, status, loading, requestMessage }: {
  sessionId: string; event: TranscriptEntry; status: RunStatus; loading: boolean; requestMessage: (id: number) => void
}) {
  if (event.kind === 'tool_call' && event.toolCallId) return <ToolStep sessionId={sessionId} call={event} result={event.result} progress={event.progress} runStatus={status} />
  if (['queued', 'diff', 'diff_unavailable', 'run_diff', 'run_diff_unavailable', 'follow_up_delivered'].includes(event.kind)) return null
  if (event.kind === 'completed' || event.kind === 'text') {
    return <div tabIndex={-1} id={'event-' + event.id} data-deferred-message={event.textDeferred ? event.id : undefined}>
      {event.textDeferred ? <Button type="button" size="xs" variant="ghost" aria-busy={loading} onClick={click => {
        click.currentTarget.parentElement?.focus({ preventScroll: true })
        requestMessage(event.id)
      }}>{loading ? 'Loading message…' : 'Load message'}</Button> : <MessageMarkdown text={event.text} />}
    </div>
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
  if (event.kind === 'tool_error') {
    return <div className="run-error" role="status"><strong>Tool failed · {event.text}</strong><pre>{event.detail}</pre></div>
  }
  if (event.kind === 'tool_call' || event.kind === 'tool_result') {
    return <StandaloneTool sessionId={sessionId} event={event} />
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
  const cancel = useCancelQueuedRun(sessionId)
  const { draft, setText, clear, rememberDelivery, releaseDelivery } = useSessionDraft(sessionId)
  const text = draft?.text ?? ''
  const overLimit = useMemo(() => {
    const limit = 100_000
    // Each Unicode code point counted by the API occupies one or two UTF-16 code units.
    if (text.length <= limit) return false
    return text.length > limit * 2 || [...text].length > limit
  }, [text])
  const [tab, setTab] = useState<'conversation' | 'changes'>('conversation')
  const [reviewRun, setReviewRun] = useState<string | null>(null)
  const changesTab = useRef<HTMLButtonElement>(null)
  const composer = useRef<HTMLTextAreaElement>(null)
  const approvals = usePublicationApprovals(sessionId, query.data?.runs.some(Run.isActive) ?? false)

  const earlierButton = useRef<HTMLButtonElement>(null)
  const conversation = useRef<HTMLDivElement>(null)
  const followLatest = useRef(true)
  const [oldestShown, setOldestShown] = useState<string | null>(null)
  const [historyEnd, setHistoryEnd] = useState<number | null>(null)
  const [searchTarget, setSearchTarget] = useState<{ id: string; query: string } | null>(null)
  const historyAnchor = useRef<{ article: HTMLElement; top: number; focusPrevious: boolean } | null>(null)
  const [awayFromLatest, setAwayFromLatest] = useState(false)
  const lastEventId = query.data?.events.at(-1)?.id
  const runCount = query.data?.runs.length
  const [openedTools, setOpenedTools] = useState<ReadonlyMap<number, readonly Activity[]>>(new Map())
  const activity = useMemo(() => {
    const events = query.data?.events ?? []
    const markers = new Map<string, Activity>()
    const transcript: Activity[] = []
    for (const event of events) {
      if (event.kind === 'tool_history') {
        markers.set(event.runId, event)
        for (const step of openedTools.get(event.id) ?? []) transcript.push(step)
      } else transcript.push(event)
    }
    if (openedTools.size) transcript.sort((a, b) => a.id - b.id)
    return { byRun: activityByRun(transcript), changes: reviewChanges(events), markers }
  }, [query.data?.events, openedTools])

  const runs = query.data?.runs ?? []
  const firstVisible = oldestShown === null
    ? Math.max(0, runs.length - historyPageSize)
    : Math.max(0, runs.findIndex(run => run.id === oldestShown))
  const deferredBodyIds = useMemo(() => {
    const window = runs.slice(firstVisible, historyEnd ?? undefined)
    const visible = new Set(window.map(run => run.id))
    const refs: MessageRef[] = (query.data?.events ?? []).filter(event => event.textDeferred && visible.has(event.runId)).map(event => event.id)
    for (const run of window) {
      if (run.promptRef) refs.push(run.promptRef)
      for (const input of run.followUps) if (input.promptRef) refs.push(input.promptRef)
    }
    return refs
  }, [runs, query.data?.events, firstVisible, historyEnd])
  const [nearbyMessages, setNearbyMessages] = useState<ReadonlySet<MessageRef>>(new Set())
  const [requestedMessage, setRequestedMessage] = useState<MessageRef | null>(null)
  useLayoutEffect(() => {
    const panel = conversation.current
    if (tab !== 'conversation' || !panel || !deferredBodyIds.length) return
    if (typeof IntersectionObserver === 'undefined') {
      setNearbyMessages(new Set(deferredBodyIds))
      return
    }
    let active = true
    const near = new Set<MessageRef>()
    const observer = new IntersectionObserver(entries => {
      if (!active) return
      for (const entry of entries) {
        const id = entry.target.getAttribute('data-deferred-instruction') ?? Number(entry.target.getAttribute('data-deferred-message'))
        if (entry.isIntersecting) near.add(id)
        else near.delete(id)
      }
      setNearbyMessages(new Set(near))
    }, { root: panel, rootMargin: '180px 0px' })
    for (const node of panel.querySelectorAll('[data-deferred-message], [data-deferred-instruction]')) observer.observe(node)
    return () => { active = false; observer.disconnect() }
  }, [deferredBodyIds, tab])
  const bodyIds = tab === 'conversation'
    ? deferredBodyIds.filter(id => id === requestedMessage || nearbyMessages.has(id)).slice(0, 32) : []
  const bodies = useMessageBodies(sessionId, bodyIds)
  function requestMessage(id: MessageRef) {
    setRequestedMessage(id)
    if (bodies.isError && bodyIds.includes(id)) void bodies.refetch()
  }
  useLayoutEffect(() => {
    const panel = conversation.current
    if (tab === 'conversation' && panel && followLatest.current) panel.scrollTop = panel.scrollHeight
  }, [tab, lastEventId, runCount, historyEnd, oldestShown])

  useLayoutEffect(() => {
    const anchor = historyAnchor.current
    const panel = conversation.current
    if (!anchor || !panel) return
    historyAnchor.current = null
    const previous = anchor.article.previousElementSibling
    if (anchor.focusPrevious && previous instanceof HTMLElement) {
      previous.focus({ preventScroll: true })
      panel.scrollTop += previous.getBoundingClientRect().top - panel.getBoundingClientRect().top
    } else {
      panel.scrollTop += anchor.article.getBoundingClientRect().top - anchor.top
    }
  }, [oldestShown])

  useLayoutEffect(() => {
    if (!searchTarget || !conversation.current) return
    const message = document.getElementById(searchTarget.id)
    if (message) return revealMessageMatch(conversation.current, message, searchTarget.query)
  }, [searchTarget])

  function jumpToLatest() {
    setSearchTarget(null)
    setHistoryEnd(null)
    setOldestShown(null)
    followLatest.current = true
    setAwayFromLatest(false)
    const panel = conversation.current
    if (panel) panel.scrollTop = panel.scrollHeight
  }

  if (query.isLoading) return <p className="center-status" role="status">Loading session…</p>
  if (!query.data) return <div className="center-status">
    <p role="alert">{query.error?.message ?? 'Session not found.'}</p>
    <Button size="sm" variant="outline" disabled={query.isFetching} onClick={() => void query.refetch()}>Retry</Button>
  </div>
  const { session } = query.data
  function showEarlier(focusPrevious: boolean) {
    const article = conversation.current?.querySelector<HTMLElement>('article.run')
    if (!firstVisible || !article || historyAnchor.current) return
    historyAnchor.current = { article, top: article.getBoundingClientRect().top, focusPrevious }
    followLatest.current = false
    setAwayFromLatest(true)
    setOldestShown(runs[Math.max(0, firstVisible - historyPageSize)].id)
  }
  const active = runs.some(Run.isActive)
  const queuedCount = runs.filter(run => run.status === 'queued').length
  const current = runs.find((run) => run.status === 'running' || run.status === 'stopping')
  const stopping = current?.status === 'stopping' || stop.isPending
  const sending = send.isPending || followUp.isPending
  const pending = approvals.query.data?.pending.filter((proposal) => !stopping && proposal.runId === current?.id) ?? []
  const decisionExpired = Boolean(approvals.decide.error && approvals.query.data &&
    !approvals.query.data.pending.some(proposal => proposal.id === approvals.decide.variables?.approvalId))
  const retrying = draft?.attemptedRun !== undefined
  const deliveryError = (send.variables?.submissionId === draft?.submissionId && send.error) ||
    (followUp.variables?.draft.submissionId === draft?.submissionId && followUp.error)
  function submit(toCurrent: boolean) {
    if (!draft || !text.trim() || overLimit || sending || session.deleting) return
    const onSuccess = () => {
      clear(draft.submissionId)
      jumpToLatest()
      setTab('conversation')
    }
    const onError = (error: Error) => {
      if (!(error instanceof UnconfirmedDelivery)) releaseDelivery(draft.submissionId)
    }
    const runId = draft.attemptedRun !== undefined ? draft.attemptedRun : toCurrent && current && !stopping ? current.id : null
    rememberDelivery(draft, runId)
    if (runId !== null) {
      send.reset()
      followUp.mutate({ runId, draft }, { onSuccess, onError })
    } else {
      followUp.reset()
      send.mutate(draft, { onSuccess, onError })
    }
  }
  const { byRun, changes } = activity
  const diffs = (reviewRun && changes.runs.get(reviewRun)) || changes.workspace
  const scopes = [{ value: '', label: 'Workspace since session start' }, ...runs.flatMap((run, index) => {
    if (!changes.runs.has(run.id)) return []
    const prompt = run.prompt.trim().replace(/\s+/g, ' ')
    return [{ value: run.id, label: `Run ${index + 1} · ${prompt.length > 60 ? prompt.slice(0, 59) + '…' : prompt}` }]
  }).reverse()]
  return <Tabs render={<section />} className="session-page" value={tab} onValueChange={(view) => {
    if (view === 'conversation' || view === 'changes') setTab(view)
  }}>
    <header className="session-header">
      <div className="session-title-row">
        <h1 title={session.title}>{session.title}</h1>
        <div className="session-header-actions">
          <SessionPolicyEditor key={sessionId} sessionId={sessionId} repositories={session.repositories} />
          <FindMessage sessionId={sessionId} runs={runs} byRun={byRun} onChoose={match => {
            followLatest.current = false
            historyAnchor.current = null
            setAwayFromLatest(true)
            const start = Math.max(0, match.runIndex - 3)
            setOldestShown(runs[start].id)
            setHistoryEnd(start + historyPageSize < runs.length ? start + historyPageSize : null)
            setTab('conversation')
            setSearchTarget({ id: match.target, query: match.query })
          }} />
          <details className="session-context">
            <summary><Layers2 size={14} /> {session.repositories.length} {session.repositories.length === 1 ? 'repo' : 'repos'}</summary>
            <div><strong>{session.environmentName}</strong>{session.repositories.map((repo) => <code key={repo}>{repo}</code>)}</div>
          </details>
        </div>
      </div>
      <div className="session-view-bar">
        <TabsList variant="line" activateOnFocus aria-label="Session views">
          <TabsTrigger value="conversation"><MessageSquare size={15} /> Conversation</TabsTrigger>
          <TabsTrigger value="changes" ref={changesTab}><CodeXml size={16} /> Changes</TabsTrigger>
        </TabsList>
        <div className="run-controls">
          {current && queuedCount > 0 && <span className="queued-count">{queuedCount} queued</span>}
          {active && <span className="run-flag" role="status"><span /> {stopping ? 'Stopping…' : pending.length ? 'Waiting for approval' : current ? 'Working' : 'Queued'}</span>}
          {current && <Button type="button" variant="outline" size="sm" disabled={stopping}
            onClick={() => stop.mutate(current.id)}><Square size={13} /> Stop run</Button>}
        </div>
      </div>
      <div className="session-notices">
        {bodies.isError && <div className="session-notice"><p role="alert">{bodies.error.message}</p>
        <Button size="sm" variant="outline" onClick={() => void bodies.refetch()}>Retry messages</Button></div>}
      {query.connection === 'disconnected' && <p role="status">Live updates disconnected. Checking for updates…</p>}
        {query.error && <div className="session-notice">
          <p role="alert">Could not refresh the session. Showing the last known state.</p>
          <Button size="xs" variant="outline" disabled={query.isFetching} onClick={() => void query.refetch()}>Retry refresh</Button>
        </div>}
        {(stop.error || cancel.error) && <p role="alert">{(stop.error || cancel.error)?.message}</p>}
      </div>
    </header>
    <TabsContent value="changes" className="feed">
      {scopes.length > 1 && <Select items={scopes} value={reviewRun ?? ''} onValueChange={setReviewRun}>
        <SelectTrigger className="change-scope" aria-label="Change comparison" size="sm"><SelectValue /></SelectTrigger>
        <SelectContent align="start">{scopes.map(scope => <SelectItem key={scope.value} value={scope.value}>{scope.label}</SelectItem>)}</SelectContent>
      </Select>}
      {current && !reviewRun && <p className="quiet">This run’s workspace snapshot is recorded when it finishes.</p>}
      {diffs.size === 0 && <p className="quiet">No workspace changes have been recorded yet.</p>}
      {[...diffs].map(([repository, event]) => <section className="diff panel" key={repository}>
        <h2>{repository}</h2>
        {event.kind.endsWith('_unavailable')
          ? <p role="alert">{event.text}</p>
          : event.detail === 'deferred' ? tab === 'changes' && <DeferredPatch sessionId={sessionId} eventId={event.id} />
          : event.text ? <FileDiffs patch={event.text} /> : <p className="quiet">No changes.</p>}
      </section>)}
    </TabsContent>
    <TabsContent value="conversation" className="feed" keepMounted ref={conversation} onScroll={(event) => {
      const panel = event.currentTarget
      if (tab !== 'conversation') return
      followLatest.current = historyEnd === null && panel.scrollHeight - panel.scrollTop - panel.clientHeight < 64
      setAwayFromLatest(!followLatest.current)
      if (!followLatest.current && firstVisible > 0) {
        if (panel.scrollTop < 32 && document.activeElement !== earlierButton.current) showEarlier(false)
        else if (oldestShown === null) setOldestShown(runs[firstVisible].id)
      }
    }}>
      {firstVisible > 0 && <Button ref={earlierButton} type="button" variant="ghost" size="sm" className="load-history"
        onClick={() => showEarlier(true)}>Show {Math.min(firstVisible, historyPageSize)} earlier runs</Button>}
      {runs.length === 0 && <div className="empty-run">
        <CodeXml size={24} /><h2>What do you want to build?</h2>
        <p className="quiet">The first instruction opens the VM and prepares every repository in this environment.</p>
      </div>}
      {runs.slice(firstVisible, historyEnd ?? undefined).map((run, offset) => {
        const entries = byRun.get(run.id) ?? []
        const marker = activity.markers.get(run.id)
        const answer = entries.find(event => event.kind === 'completed')?.text
        return <article key={run.id} className="run" tabIndex={-1} aria-label={'Run ' + (firstVisible + offset + 1)}>
          <div id={'prompt-' + run.id} tabIndex={-1} className="user-message copy-group" data-deferred-instruction={run.promptRef}>
            <span>YOU</span><InstructionBody input={run} copyLabel="Copy instruction" requestMessage={requestMessage} />
          </div>
          <div className="agent-message">
            <div className="run-heading copy-group">
              <strong>xi</strong><span className={`status status-${run.status}`}>{run.status}</span>
              {marker && <ToolHistoryButton sessionId={sessionId} marker={marker} expanded={openedTools.has(marker.id)} change={steps => {
                setOpenedTools(previous => {
                  const next = new Map(previous)
                  if (steps) next.set(marker.id, steps)
                  else next.delete(marker.id)
                  return next
                })
              }} />}
              {answer && <CopyButton label="Copy answer as Markdown" text={answer} />}
              {changes.runs.has(run.id) && <Button className="review-run" size="xs" variant="ghost" type="button"
                onClick={() => {
                  setReviewRun(run.id)
                  setTab('changes')
                  changesTab.current?.focus()
                }}>View run changes</Button>}
              {run.status === 'queued' && <Button type="button" className="cancel-queued" size="xs" variant="outline"
                disabled={cancel.isPending && cancel.variables === run.id}
                onClick={() => cancel.mutate(run.id)}>Cancel queued run</Button>}
            </div>
            {entries.map((event) => {
                if (event.kind !== 'follow_up_accepted') return <ActivityRow key={event.id} sessionId={sessionId} event={event} status={run.status}
                  loading={bodies.isFetching && bodyIds.includes(event.id)} requestMessage={requestMessage} />
                const instruction = run.followUps.find((item) => item.id === event.detail)
                if (!instruction) return null
                return <div key={event.id} id={'event-' + event.id} tabIndex={-1} className="user-message follow-up copy-group" data-deferred-instruction={instruction.promptRef}>
                  <span>YOU · {instruction.delivered ? 'Delivered' : Run.isActive(run) ? 'Awaiting delivery' : 'Not delivered'}</span>
                  <InstructionBody input={instruction} copyLabel="Copy follow-up" requestMessage={requestMessage} />
                  {!instruction.delivered && !Run.isActive(run) && !instruction.promptRef &&
                    <Button type="button" size="xs" variant="outline" disabled={sending || retrying || session.deleting}
                      onClick={() => {
                        setText(text ? text + '\n\n' + instruction.prompt : instruction.prompt)
                        composer.current?.focus()
                      }}>{text ? 'Append to draft' : 'Use in draft'}</Button>}
                </div>
              })}
          </div>
        </article>
      })}
      {historyEnd !== null && <Button type="button" size="sm" variant="ghost" className="load-history"
        onClick={() => setHistoryEnd(historyEnd + historyPageSize < runs.length ? historyEnd + historyPageSize : null)}>
        Show {Math.min(historyPageSize, runs.length - historyEnd)} later runs
      </Button>}
    </TabsContent>
    <div className="composer-wrap">
      {tab === 'conversation' && awayFromLatest && <Button className="jump-latest" type="button"
        size="sm" variant="outline" onClick={jumpToLatest}>Jump to latest</Button>}
      <PublicationApprovals sessionId={sessionId} pending={pending} grants={approvals.query.data?.grants ?? []}
        busy={approvals.decide.isPending || approvals.revoke.isPending}
        notice={decisionExpired ? 'This request is no longer pending. Check the run for the outcome.' : undefined}
        error={(decisionExpired ? undefined : approvals.decide.error?.message) ?? approvals.revoke.error?.message ?? (active ? approvals.query.error?.message : undefined)}
        onDecide={(approvalId, decision) => approvals.decide.mutate({ approvalId, decision })}
        onRevoke={(scope) => approvals.revoke.mutate(scope)} />
      <form className="composer" onSubmit={(event) => {
        event.preventDefault()
        submit(false)
      }}>
        <textarea ref={composer} aria-label="Instruction" placeholder="Give xi an instruction…" aria-describedby="composer-hint" aria-invalid={overLimit || undefined} rows={3} value={text}
          onChange={(event) => setText(event.target.value)} disabled={session.deleting}
          onKeyDown={(event) => {
            if (event.key !== 'Enter' || !(event.ctrlKey || event.metaKey) || event.shiftKey || event.altKey ||
              event.nativeEvent.isComposing || event.nativeEvent.keyCode === 229) return
            event.preventDefault()
            if (!event.repeat) submit(Boolean(current && !stopping))
          }} />
        <div className="composer-tools">
          <span className="send-shortcut"><kbd>Ctrl ↵</kbd> {retrying ? 'Retry delivery' : current && !stopping ? 'Add to current run' : active ? 'Queue' : 'Send'}</span>
          <div className="composer-actions">
            <Button size="sm" variant={!retrying && current && !stopping ? 'outline' : 'default'} type="submit"
              disabled={!text.trim() || sending || overLimit || session.deleting}>
              {sending ? 'Sending…' : retrying ? 'Retry delivery' : active ? 'Queue next run' : 'Send instruction'}
            </Button>
            {!retrying && current && !stopping && <Button size="sm" type="button"
              disabled={!text.trim() || sending || overLimit || session.deleting} onClick={() => submit(true)}>Add to current run</Button>}
          </div>
        </div>
        {overLimit && <p role="alert">Instructions can contain up to 100,000 characters. Your text has been kept.</p>}
        {deliveryError && <p role="alert">{deliveryError.message}</p>}
      </form>
      <p className="composer-hint" id="composer-hint">{retrying
        ? draft?.attemptedRun ? 'Retry uses the original follow-up and run.' : 'Retry uses the original queued instruction.'
        : current && !stopping
        ? pending.length ? 'The run is paused for approval. Live instructions wait until it resumes.'
          : 'Live instructions go to the current run at the next model call.'
        : active ? 'Queued runs start after the current run ends.' : 'xi asks before writing to GitHub.'}</p>
    </div>
  </Tabs>
}
