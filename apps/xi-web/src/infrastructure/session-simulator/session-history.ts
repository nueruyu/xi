import type { SessionHistoryGateway, SessionSnapshot } from '@/application/ports'
import type { MockSessionStore } from './store'
import type { MessageRef } from '@/domain/history'

export class MockSessionHistoryGateway implements SessionHistoryGateway {
  constructor(private store: MockSessionStore) {}

  async getSnapshot(id: string): Promise<SessionSnapshot> {
    const { session, runs, events } = this.store.get(id)
    return { session, runs, events }
  }

  async getActivityPage(id: string, after: number) {
    return this.store
      .get(id)
      .events.filter((event) => event.id > after)
      .slice(0, 100)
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

  subscribe(...args: Parameters<SessionHistoryGateway['subscribe']>) {
    return this.store.subscribe(...args)
  }
}
