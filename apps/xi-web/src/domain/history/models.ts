export type ToolOutcome = 'completed' | 'failed' | 'cancelled' | 'interrupted'
export type ToolExecutionState = 'queued' | 'running' | ToolOutcome

export interface HistoryRecord {
  readonly id: number
  readonly activityId?: number
  readonly modelRequestId?: number
  readonly outputId?: string
  readonly runId: string
  readonly kind: string
  readonly text: string
  readonly searchCharacters?: string | null
  readonly textDeferred?: boolean
  readonly detailDeferred?: boolean
  readonly toolState?: ToolExecutionState
  readonly toolCallId?: string | null
  readonly toolExecutionId?: string | null
  readonly observedAt?: string | null
  readonly detail: string | null
  readonly repository: string | null
}

export type SessionHistory = readonly HistoryRecord[]

export type MessageRef = number | string

export interface ToolHistorySummary {
  runId: string
  throughEventId: number
  eventCount: number
  counts?: ToolHistoryCounts
  groups?: readonly ToolHistoryGroup[]
}

export interface ToolHistoryGroup {
  id: number
  firstEventId: number
  counts: ToolHistoryCounts
}

export interface ToolHistoryCounts {
  calls: number
  failed: number
  cancelled: number
  interrupted: number
}
