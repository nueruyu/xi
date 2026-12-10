import type { ReactNode } from 'react'
import { TabbedPane, type usePaneLayout } from 'coding-agent-ui'
import { inspectorTabs, type useInspector } from './use-inspector'

export function Inspector({
  pane,
  inspector,
  summary,
  changes,
  usage,
  settings,
}: {
  pane: ReturnType<typeof usePaneLayout>
  inspector: ReturnType<typeof useInspector>
  summary: ReactNode
  changes: ReactNode
  usage: ReactNode
  settings: ReactNode
}) {
  const run = inspector.target.kind === 'run' ? inspector.target : null
  return (
    <TabbedPane
      id="session-details"
      label="Session inspector"
      breadcrumb={{
        root: 'Session',
        current: run ? `Run #${run.number}` : undefined,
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
        { value: 'summary', label: inspectorTabs.summary, content: summary },
        { value: 'changes', label: inspectorTabs.changes, content: pane.open && changes },
        { value: 'usage', label: inspectorTabs.usage, content: usage },
        {
          value: 'settings',
          label: inspectorTabs.settings,
          available: run === null,
          content: settings,
          keepMounted: true,
          scroll: 'content',
        },
      ]}
    />
  )
}
