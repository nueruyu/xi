import { Square } from 'lucide-react'
import { Button, Row, StatusIndicator } from 'coding-agent-ui'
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
    <Row className="run-controls">
      {current && queuedCount > 0 && <span className="queued-count">{queuedCount} queued</span>}
      <StatusIndicator
        className="run-flag"
        role="status"
        tone={workState === 'approval' ? 'warning' : 'active'}
      >
        {labels[workState]}
      </StatusIndicator>
      {current && (
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={stopping}
          onClick={() => controls.stop(current.id)}
        >
          <Square size={13} /> Stop run
        </Button>
      )}
    </Row>
  )
}
