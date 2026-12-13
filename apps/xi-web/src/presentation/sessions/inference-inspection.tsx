import { DescriptionItem, DescriptionList, Grid, Notice, RetryNotice } from 'coding-agent-ui'
import { useInferenceInspection } from '@/application/history'

function formatTime(timestamp: number | null) {
  return timestamp === null ? '—' : new Date(timestamp).toLocaleString()
}

export function InferenceInspection({
  sessionId,
  runId,
  modelRequestId,
}: {
  sessionId: string
  runId: string
  modelRequestId: number
}) {
  const { inference, loading, error, reload } = useInferenceInspection(
    sessionId,
    runId,
    modelRequestId,
  )
  if (error) {
    return <RetryNotice message={error} label="Retry inference inspection" retry={reload} />
  }
  if (!inference) {
    return <Notice>{loading ? 'Loading inference…' : 'No inference recorded.'}</Notice>
  }
  const { state, startedAt, finishedAt, durationMs } = inference
  return (
    <Grid>
      <DescriptionList variant="metadata">
        <DescriptionItem label="Status">{state[0].toUpperCase() + state.slice(1)}</DescriptionItem>
        <DescriptionItem label="Started">{formatTime(startedAt)}</DescriptionItem>
        <DescriptionItem label="Finished">{formatTime(finishedAt)}</DescriptionItem>
        <DescriptionItem label="Duration">
          {durationMs === null ? '—' : (durationMs / 1000).toFixed(1) + 's'}
        </DescriptionItem>
      </DescriptionList>
    </Grid>
  )
}
