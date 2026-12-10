import type { HistoryRecord, SessionHistory, ToolHistorySummary } from '@/domain/history'
import type { Run, SessionUsage } from '@/domain/run'
import type { Session } from '@/domain/session'

// The initial run range includes full messages for this many recent runs.
export const recentRunCount = 50
// Maximum references accepted by each archive read.
export const messageBodyBatchSize = 32
export const characterSummaryBatchSize = 256

export type MessageTextPart = 'body' | 'characters'

export type SessionConnection = 'connecting' | 'live' | 'disconnected'

export type ConversationDirection = 'latest' | 'before' | 'after' | 'at'
export type ConversationRequest =
  { direction: 'latest' } | { direction: Exclude<ConversationDirection, 'latest'>; anchor: string }

export interface ConversationPageInfo {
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

export interface InitialConversationSnapshot extends SessionSnapshot {
  conversationPage: ConversationPageInfo
  coveredRunIds: readonly string[]
  liveResumeCursor: number
  toolHistorySummaries: readonly ToolHistorySummary[]
}

export interface SessionSearchEntries {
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
