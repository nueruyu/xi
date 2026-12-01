import {
  recentRunWindowSize,
  type FullSessionHistory,
  type InitialConversationSnapshot,
  type LiveActivityBatch,
  type RunHistoryPage,
  type SessionHistoryGateway,
  type SessionSearchEntries,
} from '@/application/ports'
import { Run } from '@/domain/run'
import type { MockSessionStore } from './store'
import { isSearchableActivity, type MessageRef } from '@/domain/history'

const activityPageSize = 100

export class MockSessionHistoryGateway implements SessionHistoryGateway {
  constructor(private store: MockSessionStore) {}

  async getInitialSnapshot(id: string): Promise<InitialConversationSnapshot> {
    const { session, runs, events } = this.store.get(id)
    const included = new Set([
      ...runs.slice(-recentRunWindowSize).map((run) => run.id),
      ...runs.filter(Run.isActive).map((run) => run.id),
    ])
    return {
      session,
      runs,
      coveredRunIds: [...included],
      liveResumeCursor: events.at(-1)?.id ?? 0,
      toolHistorySummaries: [],
      events: events.filter(
        (event) => included.has(event.runId) || /^(run_)?diff/.test(event.kind),
      ),
    }
  }

  async readSessionSearchEntries(id: string): Promise<SessionSearchEntries> {
    const { runs, events } = this.store.get(id)
    return { runs, events: events.filter(isSearchableActivity) }
  }

  async readFullSessionHistory(id: string): Promise<FullSessionHistory> {
    const { session, runs, events } = this.store.get(id)
    return { session, runs, events, scope: 'full' }
  }

  async readRunHistoryPage(
    id: string,
    runIds: readonly string[],
    after: number,
  ): Promise<RunHistoryPage> {
    const matches = this.store
      .get(id)
      .events.filter((event) => event.id > after && runIds.includes(event.runId))
    const events = matches.slice(0, activityPageSize)
    return {
      events,
      nextCursor: matches.length > activityPageSize ? events.at(-1)!.id : null,
    }
  }

  async readLiveCatchUpPage(id: string, after: number): Promise<LiveActivityBatch> {
    const events = this.store
      .get(id)
      .events.filter((event) => event.id > after)
      .slice(0, activityPageSize)
    return { events, receivedThrough: events.at(-1)?.id ?? after }
  }

  async getToolPage(id: string, runId: string, after: number, through: number) {
    return this.store
      .get(id)
      .events.filter(
        (event) =>
          event.runId === runId &&
          event.kind.startsWith('tool_') &&
          event.kind !== 'tool_history' &&
          event.id > after &&
          event.id <= through,
      )
      .slice(0, 100)
  }

  async getMessageCharacters(_id: string, ids: readonly MessageRef[]) {
    return new Map(ids.map((id) => [id, null]))
  }

  async getMessageBodies(id: string, ids: readonly MessageRef[]) {
    const detail = this.store.get(id)
    const values = new Map<MessageRef, string>()
    for (const event of detail.events) if (ids.includes(event.id)) values.set(event.id, event.text)
    for (const run of detail.runs) {
      for (const input of [run, ...run.followUps]) {
        if (input.promptRef && ids.includes(input.promptRef))
          values.set(input.promptRef, input.prompt)
      }
    }
    return values
  }

  async getEvent(id: string, eventId: number) {
    const event = this.store.get(id).events.find((item) => item.id === eventId)
    if (!event) throw new Error('Event not found.')
    return event
  }

  async getPatch(id: string, eventId: number) {
    const event = this.store
      .get(id)
      .events.find(
        (item) =>
          item.id === eventId &&
          (item.kind === 'diff' || item.kind === 'run_diff') &&
          item.detail === null,
      )
    if (!event) throw new Error('Patch not found.')
    return event.text
  }

  subscribe(...args: Parameters<MockSessionStore['subscribe']>) {
    return this.store.subscribe(...args)
  }
}
