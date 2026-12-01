import type { SessionSnapshot, SessionConnection, SessionPolicy } from '@/application/ports'
import { allowedHttpsHosts } from '@/domain/environment'
import { Run } from '@/domain/run'
import type { HistoryRecord } from '@/domain/history'
import type { MockRepositoryContext } from './repository-access'

const storageKey = 'xi.mock.sessions'
export type NewActivity = Pick<HistoryRecord, 'runId' | 'kind' | 'text'> &
  Partial<Pick<HistoryRecord, 'repository' | 'detail' | 'toolCallId' | 'toolState'>>

type Listener = (event: HistoryRecord) => void
type StoredSessionSnapshot = SessionSnapshot & MockRepositoryContext

type SavedSession = Omit<StoredSessionSnapshot, 'policy'> & { policy?: Partial<SessionPolicy> }

function restorePolicy(saved?: Partial<SessionPolicy>): SessionPolicy {
  const environment = saved?.environment ?? ''
  return {
    environment,
    session: saved?.session ?? '',
    inheritedHosts: saved?.inheritedHosts ?? allowedHttpsHosts(environment, []),
  }
}

export class MockSessionStore {
  private details = new Map<string, StoredSessionSnapshot>()

  private listeners = new Map<string, Set<Listener>>()

  constructor() {
    const saved = localStorage.getItem(storageKey)
    if (!saved) return
    for (const detail of JSON.parse(saved) as SavedSession[]) {
      const runs = detail.runs.map((run): Run => ({
        ...run,
        followUps: run.followUps ?? [],
        status: Run.isInProgress(run) ? 'interrupted' : run.status,
      }))
      this.details.set(detail.session.id, { ...detail, policy: restorePolicy(detail.policy), runs })
    }
    this.save()
  }

  private save() {
    localStorage.setItem(storageKey, JSON.stringify([...this.details.values()]))
  }

  all() {
    return this.details.values()
  }

  find(id: string) {
    return this.details.get(id)
  }

  put(detail: StoredSessionSnapshot) {
    this.details.set(detail.session.id, detail)
    this.save()
  }

  remove(id: string) {
    this.details.delete(id)
    this.save()
  }

  get(id: string) {
    const detail = this.details.get(id)
    if (!detail) throw new Error('Session not found.')
    return detail
  }

  record(id: string, input: NewActivity, runs?: readonly Run[]) {
    const state = this.get(id)
    const event: HistoryRecord = {
      repository: null,
      detail: null,
      ...input,
      id: (state.events.at(-1)?.id ?? 0) + 1,
      observedAt: new Date().toISOString(),
    }
    this.put({ ...state, runs: runs ?? state.runs, events: [...state.events, event] })
    for (const listener of this.listeners.get(id) ?? []) listener(event)
  }

  subscribe(
    id: string,
    after: number,
    listener: Listener,
    onConnection?: (status: SessionConnection) => void,
  ) {
    const listeners = this.listeners.get(id) ?? new Set<Listener>()
    this.listeners.set(id, listeners)
    listeners.add(listener)
    onConnection?.('live')
    for (const event of this.get(id).events) if (event.id > after) listener(event)
    return () => {
      listeners.delete(listener)
    }
  }
}
