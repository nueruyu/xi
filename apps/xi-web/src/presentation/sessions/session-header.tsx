import type { ReactNode } from 'react'
import { ArrowUpToLine } from 'lucide-react'
import { WorkspaceToolbar } from '@/presentation/shell'
import { useSessionManagement } from '@/application/session'
import { hasGeneratedSessionTitle, type Session } from '@/domain/session'
import { Button, ConversationHeader, GeneratedTitleIndicator, Notice } from 'coding-agent-ui'

export function SessionHeader({ session, children }: { session: Session; children: ReactNode }) {
  const management = useSessionManagement(session.id)
  const suggestion =
    session.storedTitle !== null && session.summaryTitle !== session.storedTitle
      ? session.summaryTitle
      : null
  const label = 'Use suggested title'

  return (
    <>
      <WorkspaceToolbar>
        <ConversationHeader
          title={session.title}
          titleIndicator={hasGeneratedSessionTitle(session) && <GeneratedTitleIndicator />}
          subtitle={suggestion ?? undefined}
          subtitleIndicator={suggestion && <GeneratedTitleIndicator />}
          subtitleAction={
            suggestion && (
              <Button
                type="button"
                variant="ghost"
                size="icon-xs"
                aria-label={label}
                title={label}
                disabled={!management.canRename(suggestion)}
                onClick={() => management.renameSession(suggestion)}
              >
                <ArrowUpToLine />
              </Button>
            )
          }
        >
          {children}
        </ConversationHeader>
      </WorkspaceToolbar>
      {management.renameError && <Notice tone="error">{management.renameError}</Notice>}
    </>
  )
}
