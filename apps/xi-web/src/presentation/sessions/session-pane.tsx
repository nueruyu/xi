import type { ReactNode } from 'react'
import { TabbedPane } from 'coding-agent-ui'
import { sessionPaneTabs, type useSessionPane } from './use-session-pane'

export function SessionPane({
  pane,
  summary,
  changes,
  usage,
  settings,
}: {
  pane: ReturnType<typeof useSessionPane>
  summary: ReactNode
  changes: ReactNode
  usage: ReactNode
  settings: ReactNode
}) {
  return (
    <TabbedPane
      id="session-details"
      label="Session inspector"
      breadcrumb={{
        root: 'Session',
        current: pane.target ? `Run #${pane.target.number}` : undefined,
        onRoot: pane.target ? pane.inspectSession : undefined,
      }}
      open={pane.open}
      value={pane.tab}
      onChange={pane.setTab}
      onClose={() => pane.hide()}
      closeRef={pane.closeButton}
      expanded={pane.expanded}
      onToggleExpanded={pane.canSplit ? pane.toggleExpanded : undefined}
      expandLabel="Expand inspector"
      closeLabel="Close inspector"
      tabs={[
        { value: 'summary', label: sessionPaneTabs.summary, content: summary },
        { value: 'changes', label: sessionPaneTabs.changes, content: pane.open && changes },
        { value: 'usage', label: sessionPaneTabs.usage, content: usage },
        {
          value: 'settings',
          label: sessionPaneTabs.settings,
          available: pane.target === null,
          content: settings,
          keepMounted: true,
          scroll: 'content',
        },
      ]}
    />
  )
}
