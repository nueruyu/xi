import { sessionWorkState } from '@/domain/session'
import { PanelRight } from 'lucide-react'
import { useRef } from 'react'
import {
  useConversationBodies,
  useInspectedRun,
  useLiveHistory,
  useSessionConversation,
  useSessionSummary,
  useWorkspaceChanges,
} from '@/application/history'
import { usePublicationApprovals } from '@/application/publication'
import { useRunControls } from '@/application/run'
import type { Run } from '@/domain/run'
import { SessionActions } from './session-actions'
import { SessionHeader } from './session-header'
import { SessionNotices } from './session-notices'
import { RunControls } from './run-controls'
import type { HistoryRecord, ToolHistorySummary } from '@/domain/history'
import {
  Button,
  PageStatus,
  ConversationPage,
  ResizeHandle,
  SplitPane,
  usePaneLayout,
  ComposerArea,
  ComposerContext,
} from 'coding-agent-ui'
import { FindMessage } from './find-message'
import { PublicationApprovals } from './publication-approvals'
import { SessionChanges } from './session-changes'
import { SessionComposer } from './session-composer'
import { SessionConversation } from './session-conversation'
import { Inspector } from './inspector'
import { SessionConfigEditor } from './session-config-editor'
import { InspectorUsage } from './model-usage'
import { InspectionSummary } from './inspection-summary'
import { useInspector } from './use-inspector'
import { useConversationViewport } from './use-conversation-viewport'

const noRuns: readonly Run[] = []
const noEvents: readonly HistoryRecord[] = []
const noToolHistorySummaries: readonly ToolHistorySummary[] = []

export function SessionPage({ sessionId }: { sessionId: string }) {
  const query = useLiveHistory(sessionId)
  const runs = query.data?.runs ?? noRuns
  const pane = usePaneLayout('xi.session-details-width')
  const inspector = useInspector()
  const input = useRef<HTMLTextAreaElement>(null)
  const history = useSessionConversation(
    sessionId,
    runs,
    query.data?.events ?? noEvents,
    query.data?.toolHistorySummaries ?? noToolHistorySummaries,
    query.data?.conversationPage,
  )
  const runId = inspector.target.kind === 'run' ? inspector.target.id : null
  const workspace = useWorkspaceChanges(
    sessionId,
    query.data?.events ?? noEvents,
    pane.open && inspector.tab === 'changes' && query.data?.conversationPage !== undefined,
  )
  const sessionSummary = useSessionSummary(
    sessionId,
    pane.open && inspector.tab === 'summary' && runId === null,
  )
  const inspectedRun = useInspectedRun(
    sessionId,
    runId,
    pane.open && (inspector.tab === 'summary' || inspector.tab === 'usage'),
  )
  const viewport = useConversationViewport(history, !pane.coversPrimary)
  const bodies = useConversationBodies(
    sessionId,
    !pane.coversPrimary,
    history.deferredBodyIds,
    viewport.nearby,
  )
  const controls = useRunControls(sessionId, runs, query.data?.conversationPage)
  const approvals = usePublicationApprovals(sessionId, controls)

  if (query.isLoading) return <PageStatus state="loading" message="Loading session…" />
  if (!query.data)
    return (
      <PageStatus
        state="error"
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
    <ConversationPage>
      <SessionHeader session={session}>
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
          aria-label="Session inspector"
          aria-expanded={pane.open}
          aria-controls="session-details"
          onClick={() => (pane.open ? pane.hide() : pane.show())}
        >
          <PanelRight />
          <span>Inspector</span>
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
        ref={pane.measure}
        mode={pane.open ? (pane.coversPrimary ? 'full' : 'split') : 'closed'}
        secondaryWidth={pane.width}
        handle={
          <ResizeHandle
            aria-label="Resize inspector"
            aria-controls="session-details"
            {...pane.splitter}
          />
        }
        secondary={
          <Inspector
            pane={pane}
            inspector={inspector}
            summary={<InspectionSummary {...(runId === null ? sessionSummary : inspectedRun)} />}
            changes={
              <SessionChanges
                sessionId={sessionId}
                workspace={workspace}
                runId={runId}
                activeRun={current !== undefined && (runId === null || current.id === runId)}
              />
            }
            usage={
              runId === null ? (
                <InspectorUsage
                  scope="Session"
                  usage={query.data.sessionUsage?.recorded}
                  metrics={query.data.sessionUsage?.metrics}
                  missing={query.data.sessionUsage?.missingRuns}
                />
              ) : (
                <InspectorUsage
                  scope="Run"
                  usage={inspectedRun.run?.usage}
                  metrics={inspectedRun.run?.metrics}
                  loading={inspectedRun.loading}
                  error={inspectedRun.error}
                  reload={inspectedRun.reload}
                />
              )
            }
            settings={
              <SessionConfigEditor
                key={sessionId}
                sessionId={sessionId}
                active={pane.open && inspector.tab === 'settings' && runId === null}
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
          onInspectRun={(id, number, tab) => {
            inspector.inspectRun(id, number, tab)
            pane.show()
          }}
        />
        <ComposerArea jumpToLatest={viewport.awayFromLatest ? viewport.jumpToLatest : undefined}>
          {workState && <RunControls workState={workState} controls={controls} />}
          <SessionComposer
            context={
              <ComposerContext
                title={session.environmentName}
                items={session.repositories}
                itemLabel={session.repositories.length === 1 ? 'repo' : 'repos'}
              />
            }
            sessionId={sessionId}
            currentRunId={current?.id}
            stopping={stopping}
            deleting={session.deleting}
            onSent={() => {
              viewport.jumpToLatest()
              if (pane.coversPrimary) pane.hide(false)
            }}
            input={input}
            active={active}
            waiting={approvals.pending.length > 0}
          />
        </ComposerArea>
      </SplitPane>
    </ConversationPage>
  )
}
