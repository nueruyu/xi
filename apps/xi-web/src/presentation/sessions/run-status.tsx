import { RunStatus as RunStatusView } from 'coding-agent-ui'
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
  return <RunStatusView status={status} tone={tones[status]} />
}
