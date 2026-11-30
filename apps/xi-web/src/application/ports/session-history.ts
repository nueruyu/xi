import type { Activity, MessageRef } from '@/domain/history'
import type { GenerationPreview, Run, SessionUsage } from '@/domain/run'
import type { Session } from '@/domain/session'

// A compact snapshot includes full messages for the initial conversation page.
export const recentRunWindowSize = 50
// Maximum references accepted by each archive read.
export const messageBodyBatchSize = 32
export const characterSummaryBatchSize = 256

export type MessageTextPart = 'body' | 'characters'

export type SessionConnection = 'connecting' | 'live' | 'disconnected'

export interface SessionSnapshot {
  sessionUsage?: SessionUsage
  session: Session
  runs: readonly Run[]
  events: readonly Activity[]
}

export interface SessionHistoryGateway {
  getSnapshot(id: string, detail?: 'compact' | 'full' | 'search'): Promise<SessionSnapshot>
  getActivityPage(
    id: string,
    after: number,
    runIds?: readonly string[],
  ): Promise<readonly Activity[] | null>
  getToolPage(
    id: string,
    runId: string,
    after: number,
    through: number,
  ): Promise<readonly Activity[]>
  getMessageCharacters(
    id: string,
    ids: readonly MessageRef[],
  ): Promise<ReadonlyMap<MessageRef, string | null>>
  getMessageBodies(
    id: string,
    ids: readonly MessageRef[],
  ): Promise<ReadonlyMap<MessageRef, string | null>>
  getEvent(id: string, eventId: number): Promise<Activity>
  getPatch(id: string, eventId: number): Promise<string>
  subscribe(
    id: string,
    after: number,
    onEvent: (event: Activity) => void,
    onConnection?: (status: SessionConnection) => void,
    onPreview?: (preview: GenerationPreview | null) => void,
  ): () => void
}
