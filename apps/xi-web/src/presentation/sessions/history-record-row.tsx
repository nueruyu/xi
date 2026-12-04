import { terminalToolLabels, formatToolDetail } from './tool-activity'
import { isAssistantMessage, toolOutcome } from '@/domain/history'
import { shortCommit } from './format'
import { Brain, ChevronRight, CircleDot, GitPullRequest, Terminal } from 'lucide-react'
import type { RunHistoryRecord } from '@/domain/history'
import type { RunStatus } from '@/domain/run'
import { DeferredMessage } from './deferred-message'
import { MessageMarkdown } from 'coding-agent-ui'
import { DeferredToolDetail, ToolStep } from './tool-step'
import { useHistoryFoldout } from './history-foldouts'
import { eventMessageId } from './history-message-id'

function StandaloneTool({ sessionId, event }: { sessionId: string; event: RunHistoryRecord }) {
  const foldout = useHistoryFoldout(`event-${event.id}`)
  const label = `${event.kind === 'tool_call' ? 'Tool call' : 'Tool result'} · ${event.text}`
  if (!event.detail && !event.detailDeferred)
    return (
      <div className="activity-row">
        <Terminal size={14} />
        {label}
      </div>
    )
  return (
    <details className="activity-row" {...foldout}>
      <summary>
        <ChevronRight size={14} className="activity-chevron" />
        <Terminal size={14} />
        {label}
      </summary>
      {foldout.open &&
        (event.detailDeferred ? (
          <DeferredToolDetail
            sessionId={sessionId}
            eventId={event.id}
            input={event.kind === 'tool_call'}
          />
        ) : (
          <pre tabIndex={0}>{event.detail && formatToolDetail(event.detail)}</pre>
        ))}
    </details>
  )
}

function ToolReply({ event }: { event: RunHistoryRecord }) {
  const foldout = useHistoryFoldout(`event-${event.id}`)
  return (
    <details className="activity-row" {...foldout}>
      <summary>
        {event.kind === 'tool_rejected' ? 'Tool request rejected' : 'Tool response'} · {event.text}
      </summary>
      {foldout.open && <pre>{event.detail && formatToolDetail(event.detail)}</pre>}
    </details>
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
      <div className="activity-row" role="status">
        <Terminal size={14} />
        {terminalToolLabels[outcome]} · {event.text}
      </div>
    )
  }
  if (event.kind === 'tool_reply' || event.kind === 'tool_rejected')
    return <ToolReply event={event} />
  if (outcome === 'failed') {
    return (
      <div className="run-error" role="status">
        <strong>Tool failed · {event.text}</strong>
        <pre>{event.detail}</pre>
      </div>
    )
  }
  if (event.kind === 'tool_call' || outcome === 'completed')
    return <StandaloneTool sessionId={sessionId} event={event} />
  return <p className="quiet">{event.text}</p>
}

const reasoningPreviewLength = 160

export function ReasoningActivityRow({ event }: { event: RunHistoryRecord }) {
  const foldout = useHistoryFoldout(`event-${event.id}`)
  const excerpt = event.text.trim().slice(0, reasoningPreviewLength).replace(/\s+/g, ' ')
  return (
    <details className="tool-step reasoning-step" {...foldout}>
      <summary>
        <ChevronRight size={14} className="tool-chevron" />
        <Brain size={14} />
        <span className="reasoning-subject">
          {excerpt}
          {event.text.trim().length > reasoningPreviewLength ? '…' : ''}
        </span>
      </summary>
      {foldout.open && (
        <div className="tool-details">
          <MessageMarkdown text={event.text} />
        </div>
      )}
    </details>
  )
}

export function HistoryRecordRow({
  event,
  loading,
  requestMessage,
}: {
  event: RunHistoryRecord
  loading: boolean
  requestMessage: (id: number) => void
}) {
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
      'follow_up_delivered',
    ].includes(event.kind)
  )
    return null
  if (isAssistantMessage(event)) {
    return (
      <div
        className={event.kind === 'completed' ? 'answer-text' : 'progress-text'}
        tabIndex={-1}
        id={eventMessageId(event.id)}
        data-deferred-message={event.textDeferred ? event.id : undefined}
      >
        {event.textDeferred ? (
          <DeferredMessage
            loading={loading}
            label="Load message"
            load={() => requestMessage(event.id)}
          />
        ) : (
          <MessageMarkdown text={event.text} />
        )}
      </div>
    )
  }
  if (event.kind === 'pull_request') {
    return (
      <a
        className="result-link"
        href={event.text.startsWith('https://github.com/') ? event.text : undefined}
        target="_blank"
        rel="noreferrer"
      >
        <GitPullRequest size={16} />
        <span>{event.detail || 'Open pull request'}</span>
        <ChevronRight size={14} />
      </a>
    )
  }
  if (event.kind === 'failed' || event.kind === 'interrupted') {
    return (
      <p className="run-error" role="status">
        {event.text}
      </p>
    )
  }
  return (
    <div className="activity-row">
      <CircleDot size={14} />
      <span>
        {event.kind === 'commit' || event.kind === 'pushed'
          ? `${event.kind === 'commit' ? 'Commit' : 'Pushed'} ${shortCommit(event.text)}`
          : event.text}
      </span>
      {event.repository && <code>{event.repository}</code>}
    </div>
  )
}
