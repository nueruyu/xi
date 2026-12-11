import type { HistoryRecord, SessionHistory, ToolHistorySummary } from '@/domain/history'
import type { Run, SessionUsage } from '@/domain/run'
import type { Session } from '@/domain/session'

// Maximum references accepted by each archive read.
export const messageBodyBatchSize = 32
export const characterSummaryBatchSize = 256

export type MessageTextPart = 'body' | 'characters'

export type SessionConnection = 'connecting' | 'live' | 'disconnected'

export type RunPageDirection = 'latest' | 'before' | 'after' | 'at'
export type RunPageRequest =
  { direction: 'latest' } | { direction: Exclude<RunPageDirection, 'latest'>; anchor: string }

export interface RunPageInfo {
  firstRunNumber: number
  totalRuns: number
  current?: { id: string; status: 'running' | 'stopping' }
  queuedCount: number
}

export interface SessionSnapshot {
  sessionUsage?: SessionUsage
  session: Session
  runs: readonly Run[]
  events: SessionHistory
}

export interface RunPage extends SessionSnapshot {
  runPageInfo: RunPageInfo
  coveredRunIds: readonly string[]
  liveResumeCursor: number
  toolHistorySummaries: readonly ToolHistorySummary[]
}

export interface SearchableMessages {
  runs: readonly Run[]
  events: SessionHistory
}

export interface SessionChanges {
  runs: readonly Run[]
  events: SessionHistory
}

export interface FullSessionHistory extends SessionSnapshot {
  scope: 'full'
}

export interface LiveHistoryBatch {
  events: readonly HistoryRecord[]
  receivedThrough: number
}
