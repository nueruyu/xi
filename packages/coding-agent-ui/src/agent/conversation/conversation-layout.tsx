import type { ComponentProps, ReactNode } from 'react'
import type { ControlProps } from '../../ui/foundation/index.js'
import { Row, ScrollArea } from '../../ui/layout/index.js'
import { Button } from '../../ui/controls/index.js'
import { Notice } from '../../ui/content/index.js'
import { RetryNotice } from '../../ui/content/index.js'

export function ConversationPage({ children }: { children: ReactNode }) {
  return <section className="session-page">{children}</section>
}

export function ConversationHeader({
  title,
  titleIndicator,
  subtitle,
  subtitleIndicator,
  subtitleAction,
  children,
}: {
  title: string
  titleIndicator?: ReactNode
  subtitle?: string
  subtitleIndicator?: ReactNode
  subtitleAction?: ReactNode
  children: ReactNode
}) {
  return (
    <header className="session-header">
      <div className="session-heading">
        <Row gap="xs">
          <h1 title={title}>{title}</h1>
          {titleIndicator}
        </Row>
        {subtitle && (
          <Row gap="xs" data-slot="session-subtitle">
            <span title={subtitle}>{subtitle}</span>
            {subtitleIndicator}
            {subtitleAction}
          </Row>
        )}
      </div>
      <Row gap="sm" data-slot="session-header-actions">
        {children}
      </Row>
    </header>
  )
}

export function NoticeArea({ children }: { children: ReactNode }) {
  return <div className="session-notices">{children}</div>
}

export function PageStatus(
  props:
    | { state: 'loading'; message: string }
    | ({ state: 'error' } & ComponentProps<typeof RetryNotice>),
) {
  return (
    <div className="center-status">
      {props.state === 'loading' ? (
        <Notice>{props.message}</Notice>
      ) : (
        <RetryNotice
          message={props.message}
          label={props.label}
          retry={props.retry}
          disabled={props.disabled}
          size={props.size}
        />
      )}
    </div>
  )
}

export function ConversationViewport(props: ControlProps<ComponentProps<'div'>>) {
  return (
    <ScrollArea role="region" aria-label="Conversation" tabIndex={0} data-slot="feed" {...props} />
  )
}

export function VirtualHistory({
  height,
  ...props
}: ControlProps<ComponentProps<'div'>> & { height: number }) {
  return <div className="history-list" style={{ height }} {...props} />
}

export function VirtualHistoryItem({
  offset,
  index,
  ...props
}: ControlProps<ComponentProps<'div'>> & { offset: number; index: number }) {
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
          data-slot="jump-latest"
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
