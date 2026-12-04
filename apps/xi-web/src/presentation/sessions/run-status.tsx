import { StatusIndicator } from 'coding-agent-ui'
import type { RunStatus } from '@/domain/run'

const tones: Record<RunStatus, 'neutral' | 'success' | 'error'> = {
  queued: 'neutral',
  running: 'neutral',
  stopping: 'neutral',
  stopped: 'neutral',
  cancelled: 'neutral',
  completed: 'success',
  failed: 'error',
  interrupted: 'error',
}

export function RunStatusIndicator({ status }: { status: RunStatus }) {
  return (
    <StatusIndicator className={`status status-${status}`} tone={tones[status]}>
      {status}
    </StatusIndicator>
  )
}
