import type { ReactNode, Ref } from 'react'
import { ChevronRight, Maximize2, Minimize2, X } from 'lucide-react'
import { Button } from '../controls/index.js'
import { Row } from './layout.js'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '../controls/index.js'

export function TabbedPane<T extends string>({
  id,
  label,
  breadcrumb,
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
  breadcrumb?: {
    root: string
    parent?: { label: string; onClick: () => void }
    current?: string
    onRoot?: () => void
  }
  open: boolean
  value: T
  tabs: readonly {
    value: T
    label: string
    content: ReactNode
    keepMounted?: boolean
    available?: boolean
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
  const tabList = (
    <TabsList aria-label={label} variant="line">
      {tabs
        .filter((tab) => tab.available !== false)
        .map((tab) => (
          <TabsTrigger key={tab.value} value={tab.value}>
            {tab.label}
          </TabsTrigger>
        ))}
    </TabsList>
  )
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
          {breadcrumb ? (
            <nav className="pane-breadcrumb" aria-label="Inspection target">
              {breadcrumb.onRoot ? (
                <Button variant="ghost" size="xs" onClick={breadcrumb.onRoot}>
                  {breadcrumb.root}
                </Button>
              ) : (
                <span aria-current="page">{breadcrumb.root}</span>
              )}
              {breadcrumb.parent && (
                <>
                  <ChevronRight size={14} aria-hidden />
                  <Button variant="ghost" size="xs" onClick={breadcrumb.parent.onClick}>
                    {breadcrumb.parent.label}
                  </Button>
                </>
              )}
              {breadcrumb.current && (
                <>
                  <ChevronRight size={14} aria-hidden />
                  <span aria-current="page">{breadcrumb.current}</span>
                </>
              )}
            </nav>
          ) : (
            tabList
          )}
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
        {breadcrumb && <div className="session-pane-tab-row">{tabList}</div>}
        {tabs.map((tab) => (
          <TabsContent
            key={tab.value}
            value={tab.value}
            data-slot="session-detail-content"
            data-scroll={tab.scroll ?? 'pane'}
            keepMounted={tab.keepMounted}
          >
            {tab.keepMounted || (open && tab.available !== false && tab.value === value)
              ? tab.content
              : null}
          </TabsContent>
        ))}
      </Tabs>
    </aside>
  )
}
