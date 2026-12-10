import { terminalToolLabels, formatToolDetail } from './tool-activity'
import { isAssistantMessage, toolOutcome } from '@/domain/history'
import { shortCommit } from './format'
import { CircleDot, GitPullRequest, Terminal } from 'lucide-react'
import type { RunHistoryRecord } from '@/domain/history'
import type { GenerationPreview, RunStatus } from '@/domain/run'
import {
  ActivityEntry,
  ActivityDisclosure,
  ActivityError,
  ActivityLink,
  AssistantMessage,
  ReasoningActivity,
  Text,
  PreformattedText,
} from 'coding-agent-ui'
import { DeferredToolDetail, ToolStep } from './tool-step'
import { useHistoryFoldout } from './history-foldouts'
import { eventMessageId } from './history-message-id'

function StandaloneTool({ sessionId, event }: { sessionId: string; event: RunHistoryRecord }) {
  const foldout = useHistoryFoldout(`event-${event.id}`)
  const label = `${event.kind === 'tool_call' ? 'Tool call' : 'Tool result'} · ${event.text}`
  if (!event.detail && !event.detailDeferred)
    return <ActivityEntry icon={<Terminal size={14} />}>{label}</ActivityEntry>
  return (
    <ActivityDisclosure
      {...foldout}
      summary={
        <>
          <Terminal size={14} />
          {label}
        </>
      }
    >
      {foldout.open &&
        (event.detailDeferred ? (
          <DeferredToolDetail
            sessionId={sessionId}
            eventId={event.id}
            input={event.kind === 'tool_call'}
          />
        ) : (
          <PreformattedText variant="surface" tabIndex={0}>
            {event.detail && formatToolDetail(event.detail)}
          </PreformattedText>
        ))}
    </ActivityDisclosure>
  )
}

function ToolReply({ event }: { event: RunHistoryRecord }) {
  const foldout = useHistoryFoldout(`event-${event.id}`)
  return (
    <ActivityDisclosure
      {...foldout}
      summary={
        <>
          {event.kind === 'tool_rejected' ? 'Tool request rejected' : 'Tool response'} ·{' '}
          {event.text}
        </>
      }
    >
      {foldout.open && (
        <PreformattedText variant="surface">
          {event.detail && formatToolDetail(event.detail)}
        </PreformattedText>
      )}
    </ActivityDisclosure>
  )
}

export function ToolActivityRow({
  sessionId,
  event,
  status,
}: {
  sessionId: string
  event: RunHistoryRecord
  status: RunStatus
}) {
  if (event.kind === 'tool_call' && event.toolCallId)
    return <ToolStep sessionId={sessionId} call={event} runStatus={status} />
  const outcome = toolOutcome(event)
  if (outcome === 'cancelled' || outcome === 'interrupted') {
    return (
      <ActivityEntry icon={<Terminal size={14} />} announce>
        {terminalToolLabels[outcome]} · {event.text}
      </ActivityEntry>
    )
  }
  if (event.kind === 'tool_reply' || event.kind === 'tool_rejected')
    return <ToolReply event={event} />
  if (outcome === 'failed') {
    return (
      <ActivityError title={`Tool failed · ${event.text}`}>
        <PreformattedText>{event.detail}</PreformattedText>
      </ActivityError>
    )
  }
  if (event.kind === 'tool_call' || outcome === 'completed')
    return <StandaloneTool sessionId={sessionId} event={event} />
  return (
    <Text as="p" tone="muted">
      {event.text}
    </Text>
  )
}

export function ReasoningActivityRow({
  text,
  disclosureId,
}: {
  text: string
  disclosureId: string
}) {
  const foldout = useHistoryFoldout(`run-${disclosureId}`)
  return <ReasoningActivity text={text} {...foldout} />
}

export function HistoryRecordRow({
  event,
  preview,
  loading,
  requestMessage,
}: {
  event?: RunHistoryRecord
  preview?: GenerationPreview
  loading: boolean
  requestMessage: (id: number) => void
}) {
  if (!event) {
    return preview ? (
      <AssistantMessage id={`output-${preview.outputId}`} text={preview.text} streaming />
    ) : null
  }
  if (
    [
      'queued',
      'started',
      'diff',
      'diff_unavailable',
      'diff_summary',
      'run_diff_summary',
      'run_diff',
      'run_diff_unavailable',
    ].includes(event.kind)
  )
    return null
  if (isAssistantMessage(event)) {
    return (
      <AssistantMessage
        id={eventMessageId(event.id)}
        text={event.text}
        final={event.final || event.kind === 'completed'}
        deferredId={event.textDeferred ? event.id : undefined}
        loading={loading}
        load={event.textDeferred ? () => requestMessage(event.id) : undefined}
      />
    )
  }
  if (event.kind === 'pull_request') {
    return (
      <ActivityLink
        href={event.text.startsWith('https://github.com/') ? event.text : undefined}
        icon={<GitPullRequest size={16} />}
      >
        {event.detail || 'Open pull request'}
      </ActivityLink>
    )
  }
  if (event.kind === 'failed' || event.kind === 'interrupted') {
    return <ActivityError>{event.text}</ActivityError>
  }
  return (
    <ActivityEntry
      icon={<CircleDot size={14} />}
      detail={event.repository && <code>{event.repository}</code>}
    >
      {event.kind === 'commit' || event.kind === 'pushed'
        ? `${event.kind === 'commit' ? 'Commit' : 'Pushed'} ${shortCommit(event.text)}`
        : event.text}
    </ActivityEntry>
  )
}
