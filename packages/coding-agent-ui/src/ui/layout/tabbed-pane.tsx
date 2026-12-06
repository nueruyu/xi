import type { ReactNode, Ref } from 'react'
import { Maximize2, Minimize2, X } from 'lucide-react'
import { Button } from '../controls/index.js'
import { Row } from './layout.js'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '../controls/index.js'

export function TabbedPane<T extends string>({
  id,
  label,
  open,
  value,
  tabs,
  onChange,
  onClose,
  closeRef,
  expanded,
  onToggleExpanded,
  expandLabel,
  closeLabel,
}: {
  id: string
  label: string
  open: boolean
  value: T
  tabs: readonly {
    value: T
    label: string
    content: ReactNode
    keepMounted?: boolean
    scroll?: 'pane' | 'content'
  }[]
  onChange: (value: T) => void
  onClose: () => void
  closeRef?: Ref<HTMLButtonElement>
  expanded: boolean
  onToggleExpanded?: () => void
  expandLabel: string
  closeLabel: string
}) {
  return (
    <aside
      id={id}
      className="session-details"
      aria-label={label}
      hidden={!open}
      onKeyDown={(event) => {
        if (
          event.key === 'Escape' &&
          !event.defaultPrevented &&
          event.target instanceof Element &&
          !event.target.closest('[role="listbox"]')
        ) {
          event.stopPropagation()
          onClose()
        }
      }}
    >
      <Tabs
        data-slot="session-detail-tabs"
        value={value}
        onValueChange={(next) => onChange(next as T)}
      >
        <header className="session-pane-heading">
          <TabsList aria-label={label} variant="line">
            {tabs.map((tab) => (
              <TabsTrigger key={tab.value} value={tab.value}>
                {tab.label}
              </TabsTrigger>
            ))}
          </TabsList>
          <Row gap="xs" data-slot="session-pane-actions">
            {onToggleExpanded && (
              <Button
                size="icon-sm"
                variant="ghost"
                aria-label={expanded ? 'Restore split view' : expandLabel}
                onClick={onToggleExpanded}
              >
                {expanded ? <Minimize2 /> : <Maximize2 />}
              </Button>
            )}
            <Button
              size="icon-sm"
              variant="ghost"
              aria-label={closeLabel}
              ref={closeRef}
              onClick={onClose}
            >
              <X />
            </Button>
          </Row>
        </header>
        {tabs.map((tab) => (
          <TabsContent
            key={tab.value}
            value={tab.value}
            data-slot="session-detail-content"
            data-scroll={tab.scroll ?? 'pane'}
            keepMounted={tab.keepMounted}
          >
            {tab.content}
          </TabsContent>
        ))}
      </Tabs>
    </aside>
  )
}
