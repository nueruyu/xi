import { memo } from 'react'
import { toolExecutionDetails, type HistoryRecord } from '@/domain/history'
import { ToolInspectionDetail, ToolInspectionSummary } from './tool-inspection'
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
  events = [],
}: {
  pane: ReturnType<typeof usePaneLayout>
  store: ReturnType<typeof createInspectorStore>
  sessionId: string
  environment: string
  repositories: readonly string[]
  activeRunId?: string
  events?: readonly HistoryRecord[]
}) {
  const inspector = useInspector(store)
  const run = inspector.target.kind !== 'session' ? inspector.target : null
  const tool =
    inspector.target.kind === 'tool' ? toolExecutionDetails(inspector.target.call, events) : null
  const runId = run?.id ?? null
  return (
    <TabbedPane
      id="session-details"
      label="Session inspector"
      breadcrumb={{
        root: 'Session',
        current: tool ? 'Tool Execution' : run ? `Run #${run.number}` : undefined,
        parent:
          tool && run
            ? { label: `Run #${run.number}`, onClick: () => inspector.inspectRun(run.id, run.number) }
            : undefined,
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
          content: tool ? (
            <ToolInspectionSummary call={tool} />
          ) : runId === null ? (
            <SessionSummaryTab sessionId={sessionId} />
          ) : (
            <RunSummaryTab sessionId={sessionId} runId={runId} />
          ),
        },
        {
          value: 'changes',
          label: inspectorTabs.changes,
          available: tool === null,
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
          available: tool === null,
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
          content: tool && <ToolInspectionDetail sessionId={sessionId} record={tool} input />,
        },
        {
          value: 'output',
          label: inspectorTabs.output,
          available: tool !== null,
          content: tool && <ToolInspectionDetail sessionId={sessionId} record={tool.result} />,
        },
      ]}
    />
  )
})
