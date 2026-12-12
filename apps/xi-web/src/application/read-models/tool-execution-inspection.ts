import { toolOutcome, type HistoryRecord } from '@/domain/history'

export interface ToolOutputSummary {
  content: string
  originalBytes: number
  summaryBytes: number
  metadata: Record<string, unknown>
}

export interface ToolExecutionInspection {
  call: HistoryRecord
  result?: HistoryRecord
  summary: ToolOutputSummary | null
}

function readSummary(record?: HistoryRecord): ToolOutputSummary | null {
  if (!record?.detail) return null
  const data: unknown = JSON.parse(record.detail)
  if (!data || typeof data !== 'object' || Array.isArray(data)) return null
  const value = data as Record<string, unknown>
  if (
    typeof value.content !== 'string' ||
    typeof value.original_bytes !== 'number' ||
    typeof value.summary_bytes !== 'number' ||
    !value.metadata ||
    typeof value.metadata !== 'object' ||
    Array.isArray(value.metadata)
  )
    return null
  return {
    content: value.content,
    originalBytes: value.original_bytes,
    summaryBytes: value.summary_bytes,
    metadata: value.metadata as Record<string, unknown>,
  }
}

export function toolExecutionInspection(
  records: readonly HistoryRecord[],
  executionId: string,
): ToolExecutionInspection {
  const call = records.find(
    (record) => record.kind === 'tool_call' && record.toolExecutionId === executionId,
  )
  if (!call) throw new Error('Tool execution not found.')
  const result = records.filter((record) => toolOutcome(record) !== undefined).at(-1)
  const summary = readSummary(
    records.filter((record) => record.kind === 'tool_output_summary').at(-1),
  )
  return { call, result, summary }
}
