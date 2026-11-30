import { terminalToolLabels, formatToolDetail } from './tool-activity'
import { isAssistantMessage, toolOutcome } from '@/domain/history'
import { shortCommit } from './format'
import { ChevronRight, CircleDot, GitPullRequest, Terminal } from 'lucide-react'
import { useState } from 'react'
import { messageTarget, type TranscriptEntry } from '@/application/history'
import type { RunStatus } from '@/domain/run'
import { DeferredMessage } from './deferred-message'
import { MessageMarkdown } from 'coding-agent-ui'
import { DeferredToolDetail, ToolStep } from './tool-step'

function StandaloneTool({ sessionId, event }: { sessionId: string; event: TranscriptEntry }) {
  const [open, setOpen] = useState(false)
  const label = `${event.kind === 'tool_call' ? 'Tool call' : 'Tool result'} · ${event.text}`
  if (!event.detail && !event.detailDeferred)
    return (
      <div className="activity-row">
        <Terminal size={14} />
        {label}
      </div>
    )
  return (
    <details className="activity-row" onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary>
        <ChevronRight size={14} className="activity-chevron" />
        <Terminal size={14} />
        {label}
      </summary>
      {open &&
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

export function ActivityRow({
  sessionId,
  event,
  status,
  loading,
  requestMessage,
}: {
  sessionId: string
  event: TranscriptEntry
  status: RunStatus
  loading: boolean
  requestMessage: (id: number) => void
}) {
  if (event.kind === 'tool_call' && event.toolCallId)
    return <ToolStep sessionId={sessionId} call={event} runStatus={status} />
  if (
    [
      'queued',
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
        tabIndex={-1}
        id={messageTarget.event(event.id)}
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
    return (
      <details className="activity-row">
        <summary>
          {event.kind === 'tool_rejected' ? 'Tool request rejected' : 'Tool response'} ·{' '}
          {event.text}
        </summary>
        <pre>{event.detail && formatToolDetail(event.detail)}</pre>
      </details>
    )
  if (outcome === 'failed') {
    return (
      <div className="run-error" role="status">
        <strong>Tool failed · {event.text}</strong>
        <pre>{event.detail}</pre>
      </div>
    )
  }
  if (event.kind === 'tool_call' || outcome === 'completed') {
    return <StandaloneTool sessionId={sessionId} event={event} />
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
