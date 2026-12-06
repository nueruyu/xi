import type { ReactNode } from 'react'
import { TabbedPane } from 'coding-agent-ui'
import { sessionPaneTabs, type useSessionPane } from './use-session-pane'

export function SessionPane({
  pane,
  changes,
  usage,
  settings,
}: {
  pane: ReturnType<typeof useSessionPane>
  changes: ReactNode
  usage: ReactNode
  settings: ReactNode
}) {
  return (
    <TabbedPane
      id="session-details"
      label="Session details"
      open={pane.open}
      value={pane.tab}
      onChange={pane.setTab}
      onClose={() => pane.hide()}
      closeRef={pane.closeButton}
      expanded={pane.expanded}
      onToggleExpanded={pane.canSplit ? pane.toggleExpanded : undefined}
      expandLabel="Expand session details"
      closeLabel="Close session details"
      tabs={[
        { value: 'changes', label: sessionPaneTabs.changes, content: pane.open && changes },
        { value: 'usage', label: sessionPaneTabs.usage, content: usage },
        {
          value: 'settings',
          label: sessionPaneTabs.settings,
          content: settings,
          keepMounted: true,
          scroll: 'content',
        },
      ]}
    />
  )
}
