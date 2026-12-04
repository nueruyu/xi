import { sessionWorkState, type SessionWorkState } from '@/domain/session'
import { Layers2, PanelRight, Square } from 'lucide-react'
import { useRef, type CSSProperties } from 'react'
import {
  useConversationBodies,
  useLiveHistory,
  useSessionConversation,
} from '@/application/history'
import { usePublicationApprovals } from '@/application/publication'
import { useRunControls } from '@/application/run'
import type { Run } from '@/domain/run'
import { WorkspaceToolbar } from '@/presentation/shell'
import { SessionActions } from './session-actions'
import type { HistoryRecord, ToolHistorySummary } from '@/domain/history'
import { Button, RetryNotice } from 'coding-agent-ui'
import { FindMessage } from './find-message'
import { PublicationApprovals } from './publication-approvals'
import { SessionChanges } from './session-changes'
import { SessionComposer } from './session-composer'
import { SessionConversation } from './session-conversation'
import { SessionPane } from './session-pane'
import { SessionPolicyEditor } from './session-policy-editor'
import { SessionUsage } from './model-usage'
import { useChangeSelection } from './use-change-selection'
import { useSessionPane } from './use-session-pane'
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
  const pane = useSessionPane()
  const input = useRef<HTMLTextAreaElement>(null)
  const history = useSessionConversation(
    sessionId,
    runs,
    query.data?.events ?? noEvents,
    query.data?.toolHistorySummaries ?? noToolHistorySummaries,
    query.data?.conversationPage,
  )
  const changeSelection = useChangeSelection(
    sessionId,
    runs,
    query.data?.events ?? noEvents,
    query.data?.conversationPage?.firstRunNumber ?? 1,
    pane.open && pane.tab === 'changes' && query.data?.conversationPage !== undefined,
  )
  const viewport = useConversationViewport(history, !pane.coversConversation)
  const bodies = useConversationBodies(
    sessionId,
    !pane.coversConversation,
    history.deferredBodyIds,
    viewport.nearby,
  )
  const controls = useRunControls(sessionId, runs, query.data?.conversationPage)
  const approvals = usePublicationApprovals(sessionId, controls)

  function openChanges(runId: string | null) {
    changeSelection.select(runId)
    pane.show('changes')
  }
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
    <section className="session-page">
      <WorkspaceToolbar>
        <header className="session-header">
          <h1 title={session.title}>{session.title}</h1>
          <div className="session-header-actions">
            <FindMessage
              sessionId={sessionId}
              runs={runs}
              events={query.data.events}
              hasUnloadedRuns={history.runCount > runs.length}
              paged={history.paged}
              onChoose={(match) => {
                viewport.showMatch(match)
                pane.hide(false)
              }}
            />
            <Button
              ref={pane.trigger}
              variant={pane.open ? 'secondary' : 'outline'}
              size="sm"
              aria-label="Session details"
              aria-expanded={pane.open}
              aria-controls="session-details"
              onClick={() => (pane.open ? pane.hide() : pane.show())}
            >
              <PanelRight />
              <span>Details</span>
            </Button>
            <SessionActions sessionId={sessionId} />
          </div>
        </header>
      </WorkspaceToolbar>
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
      <div
        className="session-body"
        ref={pane.measure}
        data-details={pane.open ? (pane.coversConversation ? 'full' : 'split') : undefined}
        style={{ '--details-width': pane.width + 'px' } as CSSProperties}
      >
        <div className="conversation-column" inert={pane.coversConversation}>
          <SessionConversation
            sessionId={sessionId}
            history={history}
            preview={query.preview}
            openingRun={query.openingRun}
            waitingRun={
              workState === 'running' && query.connection === 'live' ? current?.id : undefined
            }
            viewport={viewport}
            bodies={bodies}
            controls={controls}
            deleting={session.deleting}
            focusComposer={() => input.current?.focus()}
            onShowChanges={openChanges}
          />
          <div className="composer-wrap">
            {viewport.awayFromLatest && (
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
            {workState && (
              <div className="run-controls">
                {current && queuedCount > 0 && (
                  <span className="queued-count">{queuedCount} queued</span>
                )}
                <span className="run-flag" role="status">
                  <span /> {workStateLabels[workState]}
                </span>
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
            )}
            <SessionComposer
              context={
                <details className="session-context">
                  <summary>
                    <Layers2 size={14} />{' '}
                    <span className="context-name">{session.environmentName}</span>
                    <span className="context-count">
                      {session.repositories.length}{' '}
                      {session.repositories.length === 1 ? 'repo' : 'repos'}
                    </span>
                  </summary>
                  <div>
                    <strong>{session.environmentName}</strong>
                    {session.repositories.map((repo) => (
                      <code key={repo}>{repo}</code>
                    ))}
                  </div>
                </details>
              }
              sessionId={sessionId}
              currentRunId={current?.id}
              stopping={stopping}
              deleting={session.deleting}
              onSent={() => {
                viewport.jumpToLatest()
                if (pane.coversConversation) pane.hide(false)
              }}
              input={input}
              active={active}
              waiting={approvals.pending.length > 0}
            />
          </div>
        </div>
        {pane.open && !pane.coversConversation && (
          <div
            className="session-details-splitter"
            role="separator"
            tabIndex={0}
            aria-label="Resize session details"
            aria-controls="session-details"
            aria-orientation="vertical"
            {...pane.splitter}
          />
        )}
        <SessionPane
          pane={pane}
          changes={
            <SessionChanges
              sessionId={sessionId}
              selection={changeSelection}
              activeRun={Boolean(current)}
            />
          }
          usage={
            <SessionUsage
              usage={query.data.sessionUsage?.recorded}
              missing={query.data.sessionUsage?.missingRuns}
            />
          }
          settings={
            <SessionPolicyEditor
              key={sessionId}
              sessionId={sessionId}
              active={pane.open && pane.tab === 'settings'}
              environment={session.environmentName}
              repositories={session.repositories}
            />
          }
        />
      </div>
    </section>
  )
}
