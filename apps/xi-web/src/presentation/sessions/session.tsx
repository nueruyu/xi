import { sessionWorkState } from '@/domain/session'
import { PanelRight } from 'lucide-react'
import { useRef } from 'react'
import {
  useConversationBodies,
  useLiveHistory,
  useSessionConversation,
} from '@/application/history'
import { usePublicationApprovals } from '@/application/publication'
import { useRunControls } from '@/application/run'
import type { Run } from '@/domain/run'
import { SessionActions } from './session-actions'
import { SessionHeader } from './session-header'
import { SessionNotices } from './session-notices'
import { RunControls } from './run-controls'
import { SessionContext } from './session-context'
import type { HistoryRecord, ToolHistorySummary } from '@/domain/history'
import { Button, Notice, ResizeHandle, RetryNotice, SplitPane } from 'coding-agent-ui'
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
  if (query.isLoading) return <Notice className="center-status">Loading session…</Notice>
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
  const { current, active, stopping } = controls
  const workState = sessionWorkState(controls, approvals.pending.length > 0, stopping)
  return (
    <section className="session-page">
      <SessionHeader title={session.title}>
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
      </SessionHeader>
      <SessionNotices history={history} bodies={bodies} query={query} controls={controls} />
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
      <SplitPane
        className="session-body"
        primaryClassName="conversation-column"
        ref={pane.measure}
        mode={pane.open ? (pane.coversConversation ? 'full' : 'split') : 'closed'}
        secondaryWidth={pane.width}
        handle={
          <ResizeHandle
            className="session-details-splitter"
            aria-label="Resize session details"
            aria-controls="session-details"
            {...pane.splitter}
          />
        }
        secondary={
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
        }
      >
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
          {workState && <RunControls workState={workState} controls={controls} />}
          <SessionComposer
            context={
              <SessionContext
                environment={session.environmentName}
                repositories={session.repositories}
              />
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
      </SplitPane>
    </section>
  )
}
