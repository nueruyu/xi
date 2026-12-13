import { sessionWorkState } from '@/domain/session'
import { PanelRight } from 'lucide-react'
import { useRef, useState } from 'react'
import { useUiPreferences } from '@/application/ui-preferences'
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
import type { HistoryRecord, ToolHistorySummary } from '@/domain/history'
import {
  Button,
  PageStatus,
  ConversationPage,
  SplitPane,
  usePaneLayout,
  ComposerArea,
  ComposerContext,
} from 'coding-agent-ui'
import { FindMessage } from './find-message'
import { PublicationApprovals } from './publication-approvals'
import { SessionComposer } from './session-composer'
import { SessionConversation } from './session-conversation'
import { Inspector } from './inspector'
import { createInspectorStore } from './use-inspector'
import { useConversationViewport } from './use-conversation-viewport'

const noRuns: readonly Run[] = []
const noEvents: readonly HistoryRecord[] = []
const noToolHistorySummaries: readonly ToolHistorySummary[] = []

export function SessionPage({ sessionId }: { sessionId: string }) {
  const query = useLiveHistory(sessionId)
  const runs = query.data?.runs ?? noRuns
  const { preferences, setInspectorOpen, setInspectorWidthFraction } = useUiPreferences()
  const pane = usePaneLayout({ open: preferences.inspectorOpen, onOpenChange: setInspectorOpen })
  const [inspector] = useState(createInspectorStore)
  const input = useRef<HTMLTextAreaElement>(null)
  const history = useSessionConversation(
    sessionId,
    runs,
    query.data?.events ?? noEvents,
    query.data?.toolHistorySummaries ?? noToolHistorySummaries,
    query.data?.runPageInfo,
  )
  const viewport = useConversationViewport(history, !pane.coversPrimary)
  const bodies = useConversationBodies(
    sessionId,
    !pane.coversPrimary,
    history.deferredBodyIds,
    viewport.nearby,
  )
  const controls = useRunControls(sessionId, runs, query.data?.runPageInfo)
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
        managedTargets={approvals.managedTargets}
        onManage={(target) => approvals.manage(target)}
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
        mode={pane.open ? (pane.coversPrimary ? 'full' : 'split') : 'closed'}
        widthFraction={preferences.inspectorWidthFraction}
        onWidthFractionChange={setInspectorWidthFraction}
        onCanSplitChange={pane.setCanSplit}
        resizeLabel="Resize inspector"
        resizeControls="session-details"
        secondary={
          <Inspector
            pane={pane}
            store={inspector}
            sessionId={sessionId}
            environment={session.environmentName}
            repositories={session.repositories}
            activeRunId={current?.id}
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
          onInspectTool={(id, number, callId, executionId) => {
            inspector.getState().inspectTool(id, number, callId, executionId)
            pane.show()
          }}
          onInspectInference={(id, number, modelRequestId) => {
            inspector.getState().inspectInference(id, number, modelRequestId)
            pane.show()
          }}
          onInspectRun={(id, number, tab) => {
            inspector.getState().inspectRun(id, number, tab)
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
