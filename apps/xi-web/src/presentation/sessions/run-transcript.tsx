import {
  acceptedFollowUp,
  type Activity,
  type MessageRef,
  type ToolHistorySummary,
} from '@/domain/history'
import { Button, CopyButton, MessageMarkdown } from 'coding-agent-ui'
import { type TranscriptEntry, type useConversationBodies } from '@/application/history'
import { Run, type GenerationPreview, type InstructionText } from '@/domain/run'
import { UsageDetails } from './model-usage'
import { ActivityRow } from './activity-row'
import { DeferredMessage } from './deferred-message'
import { ToolHistoryButton } from './tool-history-button'
import { eventMessageId, promptMessageId } from './transcript-message-id'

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

export function RunTranscript({
  sessionId,
  run,
  number,
  preview,
  entries,
  tools,
  bodies,
  actions,
}: {
  sessionId: string
  run: Run
  number: number
  preview: GenerationPreview | null
  entries: readonly TranscriptEntry[]
  tools?: {
    summary: ToolHistorySummary
    expanded: boolean
    change: (steps?: readonly Activity[]) => void
  }
  bodies: ReturnType<typeof useConversationBodies>
  actions: {
    review?: () => void
    cancel?: () => void
    cancelling: boolean
    reuse: (prompt: string) => void
    canReuse: boolean
    hasDraft: boolean
  }
}) {
  const answer = entries.find((event) => event.kind === 'completed')?.text
  const active = Run.isActive(run)
  return (
    <article className="run" data-run-id={run.id} tabIndex={-1} aria-label={`Run ${number}`}>
      <div
        id={promptMessageId(run.id)}
        tabIndex={-1}
        className="user-message copy-group"
        data-deferred-instruction={run.promptRef}
      >
        <span>YOU</span>
        <InstructionBody input={run} copyLabel="Copy instruction" request={bodies.request} />
      </div>
      <div className="agent-message">
        <div className="run-heading copy-group">
          <strong>xi</strong>
          <span className={`status status-${run.status}`}>{run.status}</span>
          {tools && <ToolHistoryButton sessionId={sessionId} {...tools} />}
          {answer && <CopyButton label="Copy answer as Markdown" text={answer} />}
          {actions.review && (
            <Button
              className="review-run"
              size="xs"
              variant="ghost"
              type="button"
              onClick={actions.review}
            >
              View run changes
            </Button>
          )}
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
        </div>
        {run.status !== 'queued' && run.status !== 'cancelled' && (
          <UsageDetails scope="Run" usage={run.usage} runId={run.id} />
        )}
        {entries.map((event) => {
          if (event.kind !== 'follow_up_accepted')
            return (
              <ActivityRow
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
                YOU ·{' '}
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
                <Button
                  type="button"
                  size="xs"
                  variant="outline"
                  disabled={!actions.canReuse}
                  onClick={() => actions.reuse(instruction.prompt)}
                >
                  {actions.hasDraft ? 'Append to draft' : 'Use in draft'}
                </Button>
              )}
            </div>
          )
        })}
        {preview && (
          <div className="generation-preview">
            {preview.toolName && <span className="quiet">Preparing {preview.toolName}</span>}
            {preview.toolName ? <pre>{preview.text}</pre> : <div>{preview.text}</div>}
          </div>
        )}
      </div>
    </article>
  )
}
