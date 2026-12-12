import { Grid, MessageMarkdown, Notice, OutputBlock, RetryNotice, Text } from 'coding-agent-ui'
import type { useToolExecutionInspection } from '@/application/history'
import { formatToolDetail } from './tool-activity'

export function ToolInspection({
  executionId,
  tab,
  inspection,
  error,
  reload,
}: ReturnType<typeof useToolExecutionInspection> & {
  executionId: string
  tab: 'summary' | 'input' | 'output'
}) {
  if (error) return <RetryNotice message={error} label="Retry tool inspection" retry={reload} />
  if (!inspection) return <Notice>Loading tool execution…</Notice>
  const { name, arguments: input, state, result, summary } = inspection
  if (tab === 'summary')
    return (
      <Grid>
        <h2>{name}</h2>
        <Text tone="muted">Execution: {executionId}</Text>
        {summary ? (
          <>
            <MessageMarkdown text={summary.content} />
            <Text tone="muted">
              Model context: {summary.originalBytes.toLocaleString()} B →{' '}
              {summary.summaryBytes.toLocaleString()} B
            </Text>
            <OutputBlock
              label="Context representation"
              text={JSON.stringify({ ...summary.metadata, summary: summary.content }, null, 2)}
            />
          </>
        ) : (
          <Notice>
            {state === 'queued' || state === 'running'
              ? 'No result yet.'
              : 'No summary recorded. Original execution retained.'}
          </Notice>
        )}
      </Grid>
    )
  const detail = tab === 'input' ? input : result
  return (
    <Grid>
      {tab === 'output' && (
        <Notice>
          Original recorded result before summarization. Large shell output may be excerpted.
        </Notice>
      )}
      {detail !== null ? (
        <OutputBlock
          label={tab === 'input' ? 'Arguments' : 'Result'}
          text={formatToolDetail(detail)}
        />
      ) : (
        <Notice>
          {tab === 'output' && (state === 'queued' || state === 'running')
            ? 'No result yet.'
            : 'No details recorded.'}
        </Notice>
      )}
    </Grid>
  )
}
