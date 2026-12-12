import type { ApiSchemas } from '@xi/api-client'
import type { ToolExecutionState } from '@/domain/history'

export interface ToolExecutionSummary {
  content: string
  originalBytes: number
  summaryBytes: number
  metadata: Record<string, unknown>
}

export interface ToolExecutionInspection {
  name: string
  arguments: string | null
  state: ToolExecutionState
  result: string | null
  summary: ToolExecutionSummary | null
}

export function toolExecutionInspection(
  execution: ApiSchemas['ToolExecutionResponse'],
): ToolExecutionInspection {
  const { summary } = execution
  return {
    name: execution.name,
    arguments: execution.arguments,
    state: execution.state,
    result: execution.result,
    summary: summary
      ? {
          content: summary.content,
          originalBytes: summary.original_bytes,
          summaryBytes: summary.summary_bytes,
          metadata: summary.metadata,
        }
      : null,
  }
}
