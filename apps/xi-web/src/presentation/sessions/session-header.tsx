import type { ReactNode } from 'react'
import { WorkspaceToolbar } from '@/presentation/shell'
import { ConversationHeader } from 'coding-agent-ui'

export function SessionHeader({ title, children }: { title: string; children: ReactNode }) {
  return (
    <WorkspaceToolbar>
      <ConversationHeader title={title}>{children}</ConversationHeader>
    </WorkspaceToolbar>
  )
}
