import { Link } from '@tanstack/react-router'
import type { RefObject } from 'react'
import { hasGeneratedSessionTitle, type SessionListItem as SessionSummary } from '@/domain/session'
import { GeneratedTitleIndicator, NavigationItem } from 'coding-agent-ui'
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
  const description = session.workState && (
    <>
      {workLabels[session.workState]}
      {session.queuedRuns > 0 && session.workState !== 'queued'
        ? ` · ${session.queuedRuns} queued`
        : ''}
    </>
  )
  return (
    <NavigationItem
      link={
        <Link
          to="/sessions/$sessionId"
          params={{ sessionId: session.id }}
          title={session.title}
          aria-label={session.title}
          aria-describedby={session.workState ? `state-${session.id}` : undefined}
          onClick={onOpen}
        />
      }
      title={session.title}
      titleIndicator={hasGeneratedSessionTitle(session) && <GeneratedTitleIndicator />}
      description={description}
      descriptionId={`state-${session.id}`}
      warning={session.workState === 'approval'}
      actions={
        <SessionMenu session={session} fallbackFocus={fallbackFocus} onDeleted={onDeleted} />
      }
    />
  )
}
