import { Grid, MessageMarkdown, Notice, OutputBlock, RetryNotice, Text } from 'coding-agent-ui'
import { useToolExecutionInspection } from '@/application/history'
import { formatToolDetail } from './tool-activity'

export function ToolInspection({
  sessionId,
  runId,
  callId,
  executionId,
  tab,
}: {
  sessionId: string
  runId: string
  callId: string
  executionId: string
  tab: 'summary' | 'input' | 'output'
}) {
  const { inspection, error, reload } = useToolExecutionInspection(
    sessionId,
    runId,
    callId,
    executionId,
  )
  if (error) return <RetryNotice message={error} label="Retry tool inspection" retry={reload} />
  if (!inspection) return <Notice>Loading tool execution…</Notice>
  const { call, result, summary } = inspection
  if (tab === 'summary')
    return (
      <Grid>
        <h2>{call.text}</h2>
        <Text tone="muted">Execution: {executionId}</Text>
        {summary ? (
          <>
            <MessageMarkdown text={summary.content} />
            <Text tone="muted">
              Model output: {summary.originalBytes.toLocaleString()} B →{' '}
              {summary.summaryBytes.toLocaleString()} B
            </Text>
            <OutputBlock
              label="Context representation"
              text={JSON.stringify({ ...summary.metadata, summary: summary.content }, null, 2)}
            />
          </>
        ) : (
          <Notice>
            {result ? 'No summary recorded. Original output retained.' : 'No result yet.'}
          </Notice>
        )}
      </Grid>
    )
  const record = tab === 'input' ? call : result
  return (
    <Grid>
      {tab === 'output' && (
        <Notice>
          Original recorded result before summarization. Large shell output may be excerpted.
        </Notice>
      )}
      {record?.detail ? (
        <OutputBlock
          label={tab === 'input' ? 'Arguments' : 'Result'}
          text={formatToolDetail(record.detail)}
        />
      ) : (
        <Notice>{record ? 'No details recorded.' : 'No result yet.'}</Notice>
      )}
    </Grid>
  )
}
