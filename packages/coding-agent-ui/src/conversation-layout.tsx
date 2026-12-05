import type { ComponentProps, ReactNode } from 'react'
import { Row, ScrollArea } from './layout.js'
import { Button } from './button.js'
import { EmptyState } from './panel.js'
import { Notice } from './notice.js'
import { RetryNotice } from './retry-notice.js'

export function ConversationPage({ children }: { children: ReactNode }) {
  return <section className="session-page">{children}</section>
}

export function ConversationHeader({ title, children }: { title: string; children: ReactNode }) {
  return (
    <header className="session-header">
      <h1 title={title}>{title}</h1>
      <Row gap="sm" className="session-header-actions">
        {children}
      </Row>
    </header>
  )
}

export function NoticeArea({ children }: { children: ReactNode }) {
  return <div className="session-notices">{children}</div>
}

export function PageLoading({ children }: { children: ReactNode }) {
  return <Notice className="center-status">{children}</Notice>
}

export function PageError(props: Omit<ComponentProps<typeof RetryNotice>, 'className' | 'style'>) {
  return <RetryNotice className="center-status" {...props} />
}

export function ConversationViewport(props: Omit<ComponentProps<'div'>, 'className' | 'style'>) {
  return (
    <ScrollArea role="region" aria-label="Conversation" tabIndex={0} className="feed" {...props} />
  )
}

export function HistoryLoadButton(
  props: Omit<ComponentProps<typeof Button>, 'className' | 'style' | 'variant' | 'size'>,
) {
  return <Button type="button" variant="ghost" size="sm" className="load-history" {...props} />
}

export function ConversationEmptyState(
  props: Omit<ComponentProps<typeof EmptyState>, 'className'>,
) {
  return <EmptyState className="empty-run" {...props} />
}

export function VirtualHistory({
  height,
  ...props
}: Omit<ComponentProps<'div'>, 'className' | 'style'> & { height: number }) {
  return <div className="history-list" style={{ height }} {...props} />
}

export function VirtualHistoryItem({
  offset,
  index,
  ...props
}: Omit<ComponentProps<'div'>, 'className' | 'style'> & { offset: number; index: number }) {
  return (
    <div
      className="history-run"
      data-index={index}
      style={{ transform: `translateY(${offset}px)` }}
      {...props}
    />
  )
}

export function ComposerArea({
  jumpToLatest,
  children,
}: {
  jumpToLatest?: () => void
  children: ReactNode
}) {
  return (
    <div className="composer-wrap">
      {jumpToLatest && (
        <Button
          className="jump-latest"
          type="button"
          size="sm"
          variant="outline"
          onClick={jumpToLatest}
        >
          Jump to latest
        </Button>
      )}
      {children}
    </div>
  )
}
