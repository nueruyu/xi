import {
  acceptedFollowUp,
  isRunActivity,
  type MessageRef,
  type RunHistory,
  type ToolHistorySummary,
} from '@/domain/history'
import { ChevronRight, GitCompareArrows } from 'lucide-react'
import { useMemo } from 'react'
import { Button, CopyButton, MessageMarkdown } from 'coding-agent-ui'
import type { useConversationBodies } from '@/application/history'
import { Run, type GenerationPreview, type InstructionText } from '@/domain/run'
import { StreamingPreview } from './streaming-preview'
import { UsageDetails } from './model-usage'
import { HistoryRecordRow } from './history-record-row'
import { DeferredMessage } from './deferred-message'
import { ReuseInstruction } from './reuse-instruction'
import { RunActivity } from './run-activity'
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
  toolSummary,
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
  toolSummary?: ToolHistorySummary
  bodies: ReturnType<typeof useConversationBodies>
  actions: {
    changes?: { open: () => void; repositories: string[] }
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
  const activityRecords = useMemo(() => records.filter(isRunActivity), [records])
  const activityPreview = preview && preview.kind !== 'text' ? preview : null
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
        {(toolSummary || activityRecords.length > 0 || activityPreview) && (
          <RunActivity
            sessionId={sessionId}
            runId={run.id}
            status={run.status}
            records={activityRecords}
            summary={toolSummary}
            preview={activityPreview}
          />
        )}
        {records.map((event) => {
          if (isRunActivity(event)) return null
          if (event.kind !== 'follow_up_accepted')
            return (
              <HistoryRecordRow
                key={event.id}
                event={event}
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
        {preview && !activityPreview && <StreamingPreview key={preview.kind} preview={preview} />}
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
          {actions.changes && (
            <Button
              className="review-run"
              size="xs"
              variant="ghost"
              onClick={actions.changes.open}
              title={actions.changes.repositories.join(', ')}
            >
              <GitCompareArrows size={14} /> View run changes{' '}
              <span className="review-target">
                {actions.changes.repositories.length === 1
                  ? actions.changes.repositories[0]
                  : actions.changes.repositories.length + ' repos'}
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
