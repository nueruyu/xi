import type {
  HistoryRecord,
  MessageRef,
  SessionHistory,
  ToolHistorySummary,
} from '@/domain/history'
import type { GenerationPreview, Run, SessionUsage } from '@/domain/run'
import type { Session } from '@/domain/session'

// The initial run range includes full messages for this many recent runs.
export const recentRunCount = 50
// Maximum references accepted by each archive read.
export const messageBodyBatchSize = 32
export const characterSummaryBatchSize = 256

export type MessageTextPart = 'body' | 'characters'

export type SessionConnection = 'connecting' | 'live' | 'disconnected'

export interface SessionSnapshot {
  sessionUsage?: SessionUsage
  session: Session
  runs: readonly Run[]
  events: SessionHistory
}

export interface InitialConversationSnapshot extends SessionSnapshot {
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

export interface RunHistoryPage {
  events: readonly HistoryRecord[]
  nextCursor: number | null
}

export interface ArchivedRunHistory {
  runIds: readonly string[]
  events: readonly HistoryRecord[]
}

export interface LiveHistoryBatch {
  events: readonly HistoryRecord[]
  receivedThrough: number
}

export interface SessionHistoryGateway {
  getInitialSnapshot(id: string): Promise<InitialConversationSnapshot>
  readSessionSearchEntries(id: string): Promise<SessionSearchEntries>
  readFullSessionHistory(id: string): Promise<FullSessionHistory>
  readRunHistoryPage(id: string, runIds: readonly string[], after: number): Promise<RunHistoryPage>
  readLiveCatchUpPage(id: string, after: number): Promise<LiveHistoryBatch | null>
  getToolPage(
    id: string,
    runId: string,
    after: number,
    through: number,
  ): Promise<readonly HistoryRecord[]>
  getMessageCharacters(
    id: string,
    ids: readonly MessageRef[],
  ): Promise<ReadonlyMap<MessageRef, string | null>>
  getMessageBodies(
    id: string,
    ids: readonly MessageRef[],
  ): Promise<ReadonlyMap<MessageRef, string | null>>
  getEvent(id: string, eventId: number): Promise<HistoryRecord>
  getPatch(id: string, eventId: number): Promise<string>
  subscribe(
    id: string,
    after: number,
    onEvent: (event: HistoryRecord) => void,
    onConnection?: (status: SessionConnection) => void,
    onPreview?: (preview: GenerationPreview | null) => void,
  ): () => void
}
