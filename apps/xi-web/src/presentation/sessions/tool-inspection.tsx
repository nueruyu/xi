import { Grid, MessageMarkdown, Notice, OutputBlock, RetryNotice, Text } from 'coding-agent-ui'
import { useHistoryRecord } from '@/application/history'
import type { HistoryRecord, RunHistoryRecord } from '@/domain/history'
import { formatToolDetail, toolOutputSummary } from './tool-activity'

export function ToolInspectionSummary({ call }: { call: RunHistoryRecord }) {
  const summary = toolOutputSummary(call)
  return (
    <Grid>
      <h2>{call.text}</h2>
      {summary ? (
        <>
          <MessageMarkdown text={summary.content} />
          <Text tone="muted">
            Model output: {summary.originalBytes.toLocaleString()} B →{' '}
            {summary.summaryBytes.toLocaleString()} B
          </Text>
        </>
      ) : (
        <Notice>
          {call.result ? 'No summary recorded. Original output retained.' : 'No result yet.'}
        </Notice>
      )}
    </Grid>
  )
}

function InspectionOutput({ record, input }: { record: HistoryRecord; input: boolean }) {
  return (
    <Grid>
      {!input && (
        <Notice>
          Original recorded result before summarization. Large shell output may be excerpted.
        </Notice>
      )}
      {record.detail ? (
        <OutputBlock label={input ? 'Arguments' : 'Result'} text={formatToolDetail(record.detail)} />
      ) : (
        <Notice>No details recorded.</Notice>
      )}
    </Grid>
  )
}

function DeferredInspectionOutput({
  sessionId,
  eventId,
  input,
}: {
  sessionId: string
  eventId: number
  input: boolean
}) {
  const { record, error, reload } = useHistoryRecord(sessionId, eventId)
  if (error) return <RetryNotice message={error} label="Retry details" retry={reload} />
  if (!record) return <Notice>Loading details…</Notice>
  return <InspectionOutput record={record} input={input} />
}

export function ToolInspectionDetail({
  sessionId,
  record,
  input = false,
}: {
  sessionId: string
  record?: HistoryRecord
  input?: boolean
}) {
  if (!record) return <Notice>No result yet.</Notice>
  return record.detailDeferred ? (
    <DeferredInspectionOutput sessionId={sessionId} eventId={record.id} input={input} />
  ) : (
    <InspectionOutput record={record} input={input} />
  )
}
