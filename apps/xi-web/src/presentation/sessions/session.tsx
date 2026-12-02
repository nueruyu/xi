import { sessionWorkState, type SessionWorkState } from '@/domain/session'
import { CodeXml, Layers2, MessageSquare, Square } from 'lucide-react'
import { useRef, useState } from 'react'
import {
  useConversationBodies,
  useReviewSelection,
  useLiveHistory,
  useSessionConversation,
} from '@/application/history'
import { usePublicationApprovals } from '@/application/publication'
import { useRunControls } from '@/application/run'
import type { Run } from '@/domain/run'
import { UsageDetails } from './model-usage'
import type { HistoryRecord, ToolHistorySummary } from '@/domain/history'
import { Button, RetryNotice, Tabs, TabsList, TabsTrigger } from 'coding-agent-ui'
import { FindMessage } from './find-message'
import { PublicationApprovals } from './publication-approvals'
import { SessionChanges } from './session-changes'
import { SessionComposer } from './session-composer'
import { SessionConversation } from './session-conversation'
import { SessionExport } from './session-export'
import { SessionPolicyEditor } from './session-policy-editor'
import { useConversationViewport } from './use-conversation-viewport'

const workStateLabels: Record<SessionWorkState, string> = {
  stopping: 'Stopping…',
  approval: 'Waiting for approval',
  running: 'Working',
  queued: 'Queued',
}
const noRuns: readonly Run[] = []
const noEvents: readonly HistoryRecord[] = []
const noToolHistorySummaries: readonly ToolHistorySummary[] = []

export function SessionPage({ sessionId }: { sessionId: string }) {
  const query = useLiveHistory(sessionId)
  const runs = query.data?.runs ?? noRuns
  const [tab, setTab] = useState<'conversation' | 'changes'>('conversation')
  const changesTab = useRef<HTMLButtonElement>(null)
  const input = useRef<HTMLTextAreaElement>(null)
  const history = useSessionConversation(
    sessionId,
    runs,
    query.data?.events ?? noEvents,
    query.data?.toolHistorySummaries ?? noToolHistorySummaries,
    query.data?.conversationPage,
  )
  const review = useReviewSelection(
    sessionId,
    runs,
    query.data?.events ?? noEvents,
    query.data?.conversationPage?.firstRunNumber ?? 1,
    tab === 'changes' && query.data?.conversationPage !== undefined,
  )
  const viewport = useConversationViewport(history, tab === 'conversation')
  const bodies = useConversationBodies(
    sessionId,
    tab === 'conversation',
    history.deferredBodyIds,
    viewport.nearby,
  )
  const controls = useRunControls(sessionId, runs, query.data?.conversationPage)
  const approvals = usePublicationApprovals(sessionId, controls)

  if (query.isLoading)
    return (
      <p className="center-status" role="status">
        Loading session…
      </p>
    )
  if (!query.data)
    return (
      <RetryNotice
        className="center-status"
        message={query.error?.message ?? 'Session not found.'}
        label="Retry"
        disabled={query.isFetching}
        retry={() => void query.refetch()}
      />
    )

  const { session } = query.data
  const { current, active, stopping, queuedCount } = controls
  const workState = sessionWorkState(controls, approvals.pending.length > 0, stopping)
  return (
    <Tabs
      render={<section />}
      className="session-page"
      value={tab}
      onValueChange={(view) => {
        if (view === 'conversation' || view === 'changes') setTab(view)
      }}
    >
      <header className="session-header">
        <div className="session-title-row">
          <h1 title={session.title}>{session.title}</h1>
          <div className="session-header-actions">
            <SessionExport sessionId={sessionId} />
            <SessionPolicyEditor
              key={sessionId}
              sessionId={sessionId}
              repositories={session.repositories}
            />
            <FindMessage
              sessionId={sessionId}
              runs={runs}
              events={query.data.events}
              hasUnloadedRuns={history.runCount > runs.length}
              paged={history.paged}
              onChoose={(match) => {
                viewport.showMatch(match)
                setTab('conversation')
              }}
            />
            <details className="session-context">
              <summary>
                <Layers2 size={14} /> {session.repositories.length}{' '}
                {session.repositories.length === 1 ? 'repo' : 'repos'}
              </summary>
              <div>
                <strong>{session.environmentName}</strong>
                {session.repositories.map((repo) => (
                  <code key={repo}>{repo}</code>
                ))}
              </div>
            </details>
          </div>
        </div>
        <div className="session-view-bar">
          <TabsList variant="line" activateOnFocus aria-label="Session views">
            <TabsTrigger value="conversation">
              <MessageSquare size={15} /> Conversation
            </TabsTrigger>
            <TabsTrigger value="changes" ref={changesTab}>
              <CodeXml size={16} /> Changes
            </TabsTrigger>
          </TabsList>
          <div className="run-controls">
            {current && queuedCount > 0 && (
              <span className="queued-count">{queuedCount} queued</span>
            )}
            {workState && (
              <span
                className="run-flag"
                role="status"
                data-working={workState === 'running' && query.connection === 'live'}
              >
                <span /> {workStateLabels[workState]}
              </span>
            )}
            {current && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={stopping}
                onClick={() => controls.stop(current.id)}
              >
                <Square size={13} /> Stop run
              </Button>
            )}
          </div>
        </div>
        {runs.length > 0 && (
          <UsageDetails
            scope="Session"
            usage={query.data.sessionUsage?.recorded}
            missing={query.data.sessionUsage?.missingRuns}
          />
        )}
        <div className="session-notices">
          {history.historyFailure && (
            <RetryNotice
              className="session-notice"
              message={history.historyFailure.message}
              label="Retry history"
              retry={history.historyFailure.retry}
            />
          )}
          {bodies.error && (
            <RetryNotice
              className="session-notice"
              message={bodies.error}
              label="Retry messages"
              retry={() => void bodies.retry()}
            />
          )}
          {query.connection === 'disconnected' && (
            <p role="status">Live updates disconnected. Checking for updates…</p>
          )}
          {query.error && (
            <RetryNotice
              className="session-notice"
              message="Could not refresh the session. Showing the last known state."
              label="Retry refresh"
              size="xs"
              disabled={query.isFetching}
              retry={() => void query.refetch()}
            />
          )}
          {controls.error && <p role="alert">{controls.error}</p>}
        </div>
      </header>
      <SessionChanges
        sessionId={sessionId}
        review={review}
        activeRun={Boolean(current)}
        visible={tab === 'changes'}
      />
      <SessionConversation
        sessionId={sessionId}
        history={history}
        preview={query.preview}
        viewport={viewport}
        bodies={bodies}
        controls={controls}
        deleting={session.deleting}
        focusComposer={() => input.current?.focus()}
        review={(runId) => {
          review.select(runId)
          setTab('changes')
          changesTab.current?.focus()
        }}
      />
      <div className="composer-wrap">
        {tab === 'conversation' && viewport.awayFromLatest && (
          <Button
            className="jump-latest"
            type="button"
            size="sm"
            variant="outline"
            onClick={viewport.jumpToLatest}
          >
            Jump to latest
          </Button>
        )}
        <PublicationApprovals
          sessionId={sessionId}
          pending={approvals.pending}
          grants={approvals.grants}
          busy={approvals.busy}
          notice={
            approvals.decisionExpired
              ? 'This request is no longer pending. Check the run for the outcome.'
              : undefined
          }
          error={approvals.error}
          onDecide={(approvalId, decision) => approvals.decide({ approvalId, decision })}
          onRevoke={(scope) => approvals.revoke(scope)}
        />
        <SessionComposer
          sessionId={sessionId}
          currentRunId={current?.id}
          stopping={stopping}
          deleting={session.deleting}
          onSent={() => {
            viewport.jumpToLatest()
            setTab('conversation')
          }}
          input={input}
          active={active}
          waiting={approvals.pending.length > 0}
        />
      </div>
    </Tabs>
  )
}
