import type { ReactNode } from 'react'
import { ChevronRight, GitCompareArrows, PanelRight } from 'lucide-react'
import { Button } from '../../ui/controls/index.js'
import { CopyButton } from '../../ui/controls/index.js'
import { MessageMarkdown } from '../../ui/content/index.js'
import { DeferredMessage } from './deferred-message.js'
import { StreamingMessage } from './streaming-message.js'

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
  streaming = false,
  deferredId,
  loading,
  load,
}: {
  id: string
  text: string
  streaming?: boolean
  deferredId?: number
  loading?: boolean
  load?: () => void
}) {
  return (
    <div
      className="assistant-text copy-group"
      tabIndex={-1}
      id={id}
      data-deferred-message={deferredId}
    >
      {load ? (
        <DeferredMessage loading={loading} label="Load message" load={load} />
      ) : streaming ? (
        <StreamingMessage kind="text" text={text} />
      ) : (
        <>
          <CopyButton label="Copy message as Markdown" text={text} />
          <MessageMarkdown text={text} />
        </>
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

export function RunInspectorButton({ number, onClick }: { number: number; onClick: () => void }) {
  return (
    <Button
      size="icon-xs"
      variant="ghost"
      aria-label={`Inspect Run #${number}`}
      title={`Inspect Run #${number}`}
      onClick={onClick}
    >
      <PanelRight />
    </Button>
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
      data-slot="review-run"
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
      data-slot="cancel-queued"
      size="xs"
      variant="outline"
      disabled={disabled}
      onClick={onClick}
    >
      Cancel queued run
    </Button>
  )
}
