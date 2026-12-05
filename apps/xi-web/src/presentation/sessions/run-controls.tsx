import { RunControls as RunControlsView } from 'coding-agent-ui'
import type { SessionWorkState } from '@/domain/session'
import type { useRunControls } from '@/application/run'

const labels: Record<SessionWorkState, string> = {
  stopping: 'Stopping…',
  approval: 'Waiting for approval',
  running: 'Working',
  queued: 'Queued',
}

export function RunControls({
  workState,
  controls,
}: {
  workState: SessionWorkState
  controls: ReturnType<typeof useRunControls>
}) {
  const { current, stopping, queuedCount } = controls
  return (
    <RunControlsView
      label={labels[workState]}
      waiting={workState === 'approval'}
      queuedCount={current ? queuedCount : 0}
      onStop={current ? () => controls.stop(current.id) : undefined}
      stopping={stopping}
    />
  )
}
