import { memo } from 'react'
import { ToolInspection } from './tool-inspection'
import { InferenceInspection } from './inference-inspection'
import { TabbedPane, type usePaneLayout } from 'coding-agent-ui'
import { inspectorTabs, useInspector, type createInspectorStore } from './use-inspector'
import { SessionChanges } from './session-changes'
import { SessionConfigEditor } from './session-config-editor'
import { InspectorUsage } from './model-usage'
import { InspectionSummary } from './inspection-summary'
import {
  useRunSummary,
  useRunUsage,
  useSessionSummary,
  useSessionUsage,
  useToolExecutionInspection,
} from '@/application/history'

function SessionSummaryTab({ sessionId }: { sessionId: string }) {
  return <InspectionSummary {...useSessionSummary(sessionId)} />
}

function RunSummaryTab({ sessionId, runId }: { sessionId: string; runId: string }) {
  return <InspectionSummary {...useRunSummary(sessionId, runId)} />
}

function SessionUsageTab({ sessionId }: { sessionId: string }) {
  const usage = useSessionUsage(sessionId)
  return (
    <InspectorUsage
      scope="Session"
      usage={usage?.recorded}
      metrics={usage?.metrics}
      missing={usage?.missingRuns}
    />
  )
}

function RunUsageTab({ sessionId, runId }: { sessionId: string; runId: string }) {
  return <InspectorUsage scope="Run" {...useRunUsage(sessionId, runId)} />
}

export const Inspector = memo(function Inspector({
  pane,
  store,
  sessionId,
  environment,
  repositories,
  activeRunId,
}: {
  pane: ReturnType<typeof usePaneLayout>
  store: ReturnType<typeof createInspectorStore>
  sessionId: string
  environment: string
  repositories: readonly string[]
  activeRunId?: string
}) {
  const inspector = useInspector(store)
  const run = inspector.target.kind !== 'session' ? inspector.target : null
  const tool = inspector.target.kind === 'tool' ? inspector.target : null
  const inference = inspector.target.kind === 'inference' ? inspector.target : null
  const runId = run?.id ?? null
  const toolDetails = useToolExecutionInspection(
    sessionId,
    pane.open && tool
      ? { runId: tool.id, callId: tool.callId, executionId: tool.executionId }
      : null,
  )
  const runParent =
    (tool || inference) && run
      ? { label: `Run #${run.number}`, onClick: () => inspector.inspectRun(run.id, run.number) }
      : undefined
  const detailLabel = tool ? 'Tool Execution' : inference ? 'Inference' : undefined
  const toolContent = (tab: 'summary' | 'input' | 'output') =>
    tool && <ToolInspection executionId={tool.executionId} tab={tab} {...toolDetails} />
  const summary = tool ? (
    toolContent('summary')
  ) : inference ? (
    <InferenceInspection
      sessionId={sessionId}
      runId={inference.id}
      modelRequestId={inference.modelRequestId}
    />
  ) : runId === null ? (
    <SessionSummaryTab sessionId={sessionId} />
  ) : (
    <RunSummaryTab sessionId={sessionId} runId={runId} />
  )
  return (
    <TabbedPane
      id="session-details"
      label="Session inspector"
      breadcrumb={{
        root: 'Session',
        current: detailLabel ?? (run ? `Run #${run.number}` : undefined),
        parent: runParent,
        onRoot: run
          ? () => {
              inspector.inspectSession()
              pane.focusClose()
            }
          : undefined,
      }}
      open={pane.open}
      value={inspector.tab}
      onChange={inspector.setTab}
      onClose={() => pane.hide()}
      closeRef={pane.closeButton}
      expanded={pane.expanded}
      onToggleExpanded={pane.canSplit ? pane.toggleExpanded : undefined}
      expandLabel="Expand inspector"
      closeLabel="Close inspector"
      tabs={[
        {
          value: 'summary',
          label: inspectorTabs.summary,
          content: summary,
        },
        {
          value: 'changes',
          label: inspectorTabs.changes,
          available: tool === null && inference === null,
          content: (
            <SessionChanges
              sessionId={sessionId}
              runId={runId}
              activeRun={activeRunId !== undefined && (runId === null || activeRunId === runId)}
            />
          ),
        },
        {
          value: 'usage',
          label: inspectorTabs.usage,
          available: tool === null && inference === null,
          content:
            runId === null ? (
              <SessionUsageTab sessionId={sessionId} />
            ) : (
              <RunUsageTab sessionId={sessionId} runId={runId} />
            ),
        },
        {
          value: 'settings',
          label: inspectorTabs.settings,
          available: run === null,
          content: (
            <SessionConfigEditor
              key={sessionId}
              sessionId={sessionId}
              active={pane.open && inspector.tab === 'settings' && runId === null}
              environment={environment}
              repositories={repositories}
            />
          ),
          keepMounted: true,
          scroll: 'content',
        },
        {
          value: 'input',
          label: inspectorTabs.input,
          available: tool !== null,
          content: toolContent('input'),
        },
        {
          value: 'output',
          label: inspectorTabs.output,
          available: tool !== null,
          content: toolContent('output'),
        },
      ]}
    />
  )
})
