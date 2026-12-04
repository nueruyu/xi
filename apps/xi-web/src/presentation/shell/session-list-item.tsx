import { Link } from '@tanstack/react-router'
import type { RefObject } from 'react'
import type { SessionListItem as SessionSummary } from '@/domain/session'
import { Row } from 'coding-agent-ui'
import { SessionMenu } from './session-menu'

const workLabels = {
  approval: 'Approval needed',
  running: 'Working',
  stopping: 'Stopping',
  queued: 'Queued',
}

export function SessionListItem({
  session,
  fallbackFocus,
  onOpen,
  onDeleted,
}: {
  session: SessionSummary
  fallbackFocus: RefObject<HTMLButtonElement | null>
  onOpen: () => void
  onDeleted: (id: string) => void
}) {
  return (
    <Row className="session-row" gap="none">
      <Link
        to="/sessions/$sessionId"
        params={{ sessionId: session.id }}
        className="session-link"
        title={session.title}
        aria-label={session.title}
        aria-describedby={session.workState ? `state-${session.id}` : undefined}
        activeProps={{ className: 'active' }}
        onClick={onOpen}
      >
        <span className="session-link-content">
          <span>{session.title}</span>
          {session.workState && (
            <small id={`state-${session.id}`} data-work-state={session.workState}>
              {workLabels[session.workState]}
              {session.queuedRuns > 0 && session.workState !== 'queued'
                ? ` · ${session.queuedRuns} queued`
                : ''}
            </small>
          )}
        </span>
      </Link>
      <SessionMenu session={session} fallbackFocus={fallbackFocus} onDeleted={onDeleted} />
    </Row>
  )
}
