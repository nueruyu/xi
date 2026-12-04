import {
  acceptedFollowUp,
  type HistoryRecord,
  type MessageRef,
  type RunHistory,
  type ToolHistorySummary,
} from '@/domain/history'
import { ChevronRight, GitCompareArrows } from 'lucide-react'
import { useMemo } from 'react'
import { groupToolActivity, ToolActivityGroup } from './tool-activity-group'
import { Button, CopyButton, MessageMarkdown } from 'coding-agent-ui'
import type { useConversationBodies } from '@/application/history'
import { Run, type GenerationPreview, type InstructionText } from '@/domain/run'
import { StreamingPreview } from './streaming-preview'
import { UsageDetails } from './model-usage'
import { HistoryRecordRow } from './history-record-row'
import { DeferredMessage } from './deferred-message'
import { ReuseInstruction } from './reuse-instruction'
import { ToolHistoryButton } from './tool-history-button'
import { eventMessageId, promptMessageId } from './history-message-id'

function InstructionBody({
  input,
  copyLabel,
  request,
}: {
  input: InstructionText
  copyLabel: string
  request: (id: MessageRef) => void
}) {
  if (!input.promptRef)
    return (
      <>
        <CopyButton label={copyLabel} text={input.prompt} />
        <MessageMarkdown text={input.prompt} />
      </>
    )
  const ref = input.promptRef
  return (
    <>
      <p className="quiet">{input.prompt}…</p>
      <DeferredMessage label="Load full instruction" load={() => request(ref)} />
    </>
  )
}

export function RunHistoryView({
  sessionId,
  run,
  number,
  preview,
  openingWorkspace,
  waitingForResponse,
  records,
  tools,
  bodies,
  actions,
}: {
  sessionId: string
  run: Run
  number: number
  waitingForResponse: boolean
  preview: GenerationPreview | null
  openingWorkspace: boolean
  records: RunHistory
  tools?: {
    summary: ToolHistorySummary
    expanded: boolean
    change: (steps?: readonly HistoryRecord[]) => void
  }
  bodies: ReturnType<typeof useConversationBodies>
  actions: {
    review?: { open: () => void; repositories: string[] }
    cancel?: () => void
    cancelling: boolean
    deleting: boolean
    focusComposer: () => void
  }
}) {
  const answer = records.find((event) => event.kind === 'completed')?.text
  const active = Run.isActive(run)
  const thinking =
    waitingForResponse &&
    !preview &&
    !answer &&
    !records.some((record) => record.kind === 'tool_call' && record.toolCallId && !record.result)
  const entries = useMemo(() => groupToolActivity(records), [records])
  return (
    <article className="run" data-run-id={run.id} tabIndex={-1} aria-label={`Run ${number}`}>
      <div
        id={promptMessageId(run.id)}
        tabIndex={-1}
        className="user-message copy-group"
        data-deferred-instruction={run.promptRef}
      >
        <span>You</span>
        <InstructionBody input={run} copyLabel="Copy instruction" request={bodies.request} />
      </div>
      <div className="agent-message">
        {tools && (
          <div className="archived-tools">
            <ToolHistoryButton sessionId={sessionId} {...tools} />
          </div>
        )}
        {entries.map((event) => {
          if ('calls' in event)
            return (
              <ToolActivityGroup
                key={event.calls[0].id}
                calls={event.calls}
                sessionId={sessionId}
                status={run.status}
              />
            )
          if (event.kind !== 'follow_up_accepted')
            return (
              <HistoryRecordRow
                key={event.id}
                sessionId={sessionId}
                event={event}
                status={run.status}
                loading={bodies.isLoading(event.id)}
                requestMessage={bodies.request}
              />
            )
          const instruction = acceptedFollowUp(run, event)
          if (!instruction) return null
          return (
            <div
              key={event.id}
              id={eventMessageId(event.id)}
              tabIndex={-1}
              className="user-message follow-up copy-group"
              data-deferred-instruction={instruction.promptRef}
            >
              <span>
                You ·{' '}
                {instruction.delivered
                  ? 'Delivered'
                  : active
                    ? 'Awaiting delivery'
                    : 'Not delivered'}
              </span>
              <InstructionBody
                input={instruction}
                copyLabel="Copy follow-up"
                request={bodies.request}
              />
              {!instruction.delivered && !active && !instruction.promptRef && (
                <ReuseInstruction
                  sessionId={sessionId}
                  prompt={instruction.prompt}
                  deleting={actions.deleting}
                  onReuse={actions.focusComposer}
                />
              )}
            </div>
          )
        })}
        {preview && <StreamingPreview key={preview.toolName ?? ''} preview={preview} />}
        <footer className="run-footer copy-group">
          {openingWorkspace || thinking ? (
            <span className="thinking-indicator" role="status">
              <span aria-hidden="true">
                <i />
                <i />
                <i />
              </span>{' '}
              {openingWorkspace ? 'Opening the session workspace…' : 'Thinking…'}
            </span>
          ) : (
            <span className={`status status-${run.status}`}>{run.status}</span>
          )}
          {run.usage && <UsageDetails scope="Run" usage={run.usage} runId={run.id} />}
          {actions.review && (
            <Button
              className="review-run"
              size="xs"
              variant="ghost"
              onClick={actions.review.open}
              title={actions.review.repositories.join(', ')}
            >
              <GitCompareArrows size={14} /> View run changes{' '}
              <span className="review-target">
                {actions.review.repositories.length === 1
                  ? actions.review.repositories[0]
                  : actions.review.repositories.length + ' repos'}
              </span>
              <ChevronRight size={12} />
            </Button>
          )}
          {answer && <CopyButton label="Copy answer as Markdown" text={answer} />}
          {actions.cancel && (
            <Button
              type="button"
              className="cancel-queued"
              size="xs"
              variant="outline"
              disabled={actions.cancelling}
              onClick={actions.cancel}
            >
              Cancel queued run
            </Button>
          )}
        </footer>
      </div>
    </article>
  )
}
