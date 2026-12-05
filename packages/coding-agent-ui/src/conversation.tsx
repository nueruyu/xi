import type { ReactNode } from 'react'
import { ChevronRight, GitCompareArrows } from 'lucide-react'
import { Button } from './button.js'
import { CopyButton } from './copy-button.js'
import { MessageMarkdown } from './message-markdown.js'
import { DeferredMessage } from './deferred-message.js'
import { StatusIndicator } from './status-indicator.js'

export function UserMessage({
  id,
  label,
  text,
  deferredId,
  load,
  copyLabel,
  followUp = false,
  children,
}: {
  id: string
  label: ReactNode
  text: string
  deferredId?: string | number
  load?: () => void
  copyLabel: string
  followUp?: boolean
  children?: ReactNode
}) {
  return (
    <div
      id={id}
      tabIndex={-1}
      className={followUp ? 'user-message follow-up copy-group' : 'user-message copy-group'}
      data-deferred-instruction={deferredId}
    >
      <span>{label}</span>
      {load ? (
        <>
          <p className="quiet">{text}…</p>
          <DeferredMessage label="Load full instruction" load={load} />
        </>
      ) : (
        <>
          <CopyButton label={copyLabel} text={text} />
          <MessageMarkdown text={text} />
        </>
      )}
      {children}
    </div>
  )
}

export function AssistantMessage({
  id,
  text,
  final,
  deferredId,
  loading,
  load,
}: {
  id: string
  text: string
  final?: boolean
  deferredId?: number
  loading?: boolean
  load?: () => void
}) {
  return (
    <div
      className={final ? 'answer-text' : 'progress-text'}
      tabIndex={-1}
      id={id}
      data-deferred-message={deferredId}
    >
      {load ? (
        <DeferredMessage loading={loading} label="Load message" load={load} />
      ) : (
        <MessageMarkdown text={text} />
      )}
    </div>
  )
}

export function RunView({
  id,
  number,
  instruction,
  footer,
  children,
}: {
  id: string
  number: number
  instruction: ReactNode
  footer: ReactNode
  children: ReactNode
}) {
  return (
    <article className="run" data-run-id={id} tabIndex={-1} aria-label={`Run ${number}`}>
      {instruction}
      <div className="agent-message">
        {children}
        <footer className="run-footer copy-group">{footer}</footer>
      </div>
    </article>
  )
}

export function RunStatus({
  status,
  tone,
}: {
  status: string
  tone: 'neutral' | 'success' | 'error'
}) {
  return (
    <StatusIndicator className="status" tone={tone}>
      {status}
    </StatusIndicator>
  )
}

export function RunChangesButton({
  repositories,
  onClick,
}: {
  repositories: readonly string[]
  onClick: () => void
}) {
  return (
    <Button
      className="review-run"
      size="xs"
      variant="ghost"
      onClick={onClick}
      title={repositories.join(', ')}
    >
      <GitCompareArrows size={14} /> View run changes{' '}
      <span className="review-target">
        {repositories.length === 1 ? repositories[0] : repositories.length + ' repos'}
      </span>
      <ChevronRight size={12} />
    </Button>
  )
}

export function CancelRunButton({
  disabled,
  onClick,
}: {
  disabled?: boolean
  onClick: () => void
}) {
  return (
    <Button
      type="button"
      className="cancel-queued"
      size="xs"
      variant="outline"
      disabled={disabled}
      onClick={onClick}
    >
      Cancel queued run
    </Button>
  )
}
