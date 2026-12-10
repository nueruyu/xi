import {
  buildRunTimeline,
  type FollowUpMessage,
  type RunHistory,
  type ToolHistorySummary,
} from '@/domain/history'
import { useMemo } from 'react'
import {
  CopyButton,
  ActivityIndicator,
  RunView,
  RunChangesButton,
  CancelRunButton,
} from 'coding-agent-ui'
import { useRunActivity, type useConversationBodies } from '@/application/history'
import { Run, type GenerationPreview } from '@/domain/run'
import { StreamingPreview } from './streaming-preview'
import { UsageDetails } from './model-usage'
import { HistoryRecordRow } from './history-record-row'
import { InstructionMessage } from './instruction-message'
import { ReuseInstruction } from './reuse-instruction'
import { RunActivity } from './run-activity'
import { eventMessageId, promptMessageId } from './history-message-id'
import { RunStatusIndicator } from './run-status'
import { useOpenRunActivity } from './history-foldouts'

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
  const completion = records.find((event) => event.kind === 'completed')
  const answer = completion?.text ||
    completion?.finalOutputIds
      ?.map((id) => records.find((event) => event.outputId === id)?.text)
      .filter(Boolean)
      .join('\n\n')
  const active = Run.isActive(run)
  const thinking =
    waitingForResponse &&
    !preview &&
    !answer &&
    !records.some((record) => record.kind === 'tool_call' && record.toolCallId && !record.result)
  const activityOpen = useOpenRunActivity(run.id)
  const activity = useRunActivity(sessionId, run.id, records, toolSummary, activityOpen)
  const activityPreview = preview && preview.kind !== 'text' ? preview : null
  const hasActivityPreview = activityPreview !== null
  const textPreview =
    preview?.kind === 'text' &&
    !records.some((event) => event.outputId && event.outputId === preview.outputId)
      ? preview
      : null
  const timeline = useMemo(
    () => buildRunTimeline(run, activity.entries, activity.summary, hasActivityPreview),
    [run, activity.entries, activity.summary, hasActivityPreview],
  )

  function followUp({ input, eventId }: FollowUpMessage, delivered: boolean) {
    const label = delivered
      ? 'You'
      : active
        ? 'You · Awaiting delivery'
        : input.delivered
          ? 'You · Delivered'
          : 'You · Not delivered'
    return (
      <InstructionMessage
        key={input.id}
        id={eventId === undefined ? promptMessageId(input.id) : eventMessageId(eventId)}
        input={input}
        followUp
        label={label}
        copyLabel="Copy follow-up"
        request={bodies.request}
      >
        {!delivered && !input.delivered && !active && !input.promptRef && (
          <ReuseInstruction
            sessionId={sessionId}
            prompt={input.prompt}
            deleting={actions.deleting}
            onReuse={actions.focusComposer}
          />
        )}
      </InstructionMessage>
    )
  }
  return (
    <RunView
      id={run.id}
      number={number}
      instruction={
        <InstructionMessage
          id={promptMessageId(run.id)}
          input={run}
          label="You"
          copyLabel="Copy instruction"
          request={bodies.request}
        />
      }
      footer={
        <>
          {openingWorkspace || thinking ? (
            <ActivityIndicator>
              {openingWorkspace ? 'Opening the session workspace…' : 'Thinking…'}
            </ActivityIndicator>
          ) : (
            <RunStatusIndicator status={run.status} />
          )}
          {(run.usage || run.metrics) && (
            <UsageDetails scope="Run" usage={run.usage} metrics={run.metrics} runId={run.id} />
          )}
          {actions.changes && (
            <RunChangesButton
              repositories={actions.changes.repositories}
              onClick={actions.changes.open}
            />
          )}
          {answer && <CopyButton label="Copy answer as Markdown" text={answer} />}
          {actions.cancel && (
            <CancelRunButton disabled={actions.cancelling} onClick={actions.cancel} />
          )}
        </>
      }
    >
      {[
        ...timeline.items.map((item) => {
          if (item.kind === 'activity')
            return (
              <RunActivity
                key={`activity-${item.id}`}
                sessionId={sessionId}
                runId={run.id}
                status={run.status}
                activityId={item.id}
                records={item.records}
                counts={item.counts}
                archive={item.archived ? activity : undefined}
                preview={item.id === timeline.previewActivityId ? activityPreview : null}
              />
            )
          if (item.kind === 'follow-up') return followUp(item, true)
          const event = item.event
          return (
            <HistoryRecordRow
              key={event.outputId ? `output-${event.outputId}` : event.id}
              event={event}
              loading={bodies.isLoading(event.id)}
              requestMessage={bodies.request}
            />
          )
        }),
        textPreview?.outputId ? (
          <HistoryRecordRow
            key={`output-${textPreview.outputId}`}
            preview={textPreview}
            loading={false}
            requestMessage={bodies.request}
          />
        ) : textPreview ? (
          <StreamingPreview key={textPreview.kind} preview={textPreview} />
        ) : null,
      ]}
      {timeline.pendingFollowUps.map((item) => followUp(item, false))}
    </RunView>
  )
}
