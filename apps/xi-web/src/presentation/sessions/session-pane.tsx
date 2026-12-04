import { Maximize2, Minimize2, X } from 'lucide-react'
import { type ReactNode } from 'react'
import { Button, Tabs, TabsContent, TabsList, TabsTrigger, Row } from 'coding-agent-ui'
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
    <aside
      id="session-details"
      className="session-details"
      aria-label="Session details"
      hidden={!pane.open}
      onKeyDown={(event) => {
        if (
          event.key === 'Escape' &&
          !event.defaultPrevented &&
          event.target instanceof Element &&
          !event.target.closest('[role="listbox"]')
        ) {
          event.stopPropagation()
          pane.hide()
        }
      }}
    >
      <Tabs
        className="session-detail-tabs"
        value={pane.tab}
        onValueChange={(value) => pane.setTab(value as keyof typeof sessionPaneTabs)}
      >
        <header className="session-pane-heading">
          <TabsList aria-label="Session details" variant="line">
            {Object.entries(sessionPaneTabs).map(([tab, label]) => (
              <TabsTrigger key={tab} value={tab}>
                {label}
              </TabsTrigger>
            ))}
          </TabsList>
          <Row gap="xs" className="session-pane-actions">
            {pane.canSplit && (
              <Button
                size="icon-sm"
                variant="ghost"
                aria-label={pane.expanded ? 'Restore split view' : 'Expand session details'}
                onClick={pane.toggleExpanded}
              >
                {pane.expanded ? <Minimize2 /> : <Maximize2 />}
              </Button>
            )}
            <Button
              size="icon-sm"
              variant="ghost"
              aria-label="Close session details"
              ref={pane.closeButton}
              onClick={() => pane.hide()}
            >
              <X />
            </Button>
          </Row>
        </header>
        <TabsContent value="changes" className="session-detail-content">
          {pane.open && changes}
        </TabsContent>
        <TabsContent value="usage" className="session-detail-content">
          {usage}
        </TabsContent>
        <TabsContent value="settings" className="session-detail-content" keepMounted>
          {settings}
        </TabsContent>
      </Tabs>
    </aside>
  )
}
