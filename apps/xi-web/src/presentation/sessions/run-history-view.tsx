import {
  buildRunTimeline,
  isInferenceActivity,
  type FollowUpMessage,
  type RunHistory,
  type ToolHistorySummary,
} from '@/domain/history'
import { useMemo } from 'react'
import {
  AssistantMessage,
  ActivityIndicator,
  RunView,
  RunChangesButton,
  RunInspectorButton,
  CancelRunButton,
} from 'coding-agent-ui'
import { useRunActivity, type useConversationBodies } from '@/application/history'
import { Run, type GenerationPreview } from '@/domain/run'
import { RunUsageButton } from './model-usage'
import { HistoryRecordRow } from './history-record-row'
import { InstructionMessage } from './instruction-message'
import { ReuseInstruction } from './reuse-instruction'
import { RunActivity } from './run-activity'
import { eventMessageId, promptMessageId } from './history-message-id'
import { RunStatusIndicator } from './run-status'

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
    inspect: () => void
    inspectTool?: (callId: string, executionId: string) => void
    inspectInference?: (activityId: number) => void
    usage: () => void
    changes?: { open: () => void; repositories: string[] }
    cancel?: () => void
    cancelling: boolean
    deleting: boolean
    focusComposer: () => void
  }
}) {
  const active = Run.isActive(run)
  const thinking =
    waitingForResponse &&
    active &&
    !preview &&
    !records.some(isInferenceActivity) &&
    !records.some((record) => record.kind === 'tool_call' && record.toolCallId && !record.result)
  const activity = useRunActivity(sessionId, run.id, records, toolSummary)
  const timeline = useMemo(
    () => buildRunTimeline(run, activity.entries, activity.summary, preview),
    [run, activity.entries, activity.summary, preview],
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
          <RunInspectorButton number={number} onClick={actions.inspect} />
          {(run.usage || run.metrics) && (
            <RunUsageButton usage={run.usage} onClick={actions.usage} />
          )}
          {actions.changes && (
            <RunChangesButton
              repositories={actions.changes.repositories}
              onClick={actions.changes.open}
            />
          )}
          {actions.cancel && (
            <CancelRunButton disabled={actions.cancelling} onClick={actions.cancel} />
          )}
        </>
      }
    >
      {timeline.items.map((item) => {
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
              onInspectTool={actions.inspectTool}
              onInspectInference={
                actions.inspectInference ? () => actions.inspectInference?.(item.id) : undefined
              }
              archive={item.archived ? activity : undefined}
              preview={item.id === timeline.previewActivityId ? timeline.activityPreview : null}
            />
          )
        if (item.kind === 'follow-up') return followUp(item, true)
        if (item.kind === 'assistant') {
          const deferred = item.deferredId
          return (
            <AssistantMessage
              key={item.key}
              id={item.eventId === undefined ? item.key : eventMessageId(item.eventId)}
              text={item.text}
              streaming={item.streaming}
              deferredId={deferred}
              loading={deferred !== undefined && bodies.isLoading(deferred)}
              load={deferred === undefined ? undefined : () => bodies.request(deferred)}
            />
          )
        }
        return <HistoryRecordRow key={item.event.id} event={item.event} />
      })}
      {timeline.pendingFollowUps.map((item) => followUp(item, false))}
    </RunView>
  )
}
