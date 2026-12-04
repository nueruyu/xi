import type { ReactNode } from 'react'
import { WorkspaceToolbar } from '@/presentation/shell'
import { Row } from 'coding-agent-ui'

export function SessionHeader({ title, children }: { title: string; children: ReactNode }) {
  return (
    <WorkspaceToolbar>
      <header className="session-header">
        <h1 title={title}>{title}</h1>
        <Row gap="sm" className="session-header-actions">
          {children}
        </Row>
      </header>
    </WorkspaceToolbar>
  )
}
