import { allowedHttpsHosts } from '@xi/shared/network-policy'
import { HttpError } from '../http.js'
import {
  runInProgress,
  type StoredRun,
  type StoredEvent,
  type StoredSnapshot,
  type StoredPolicy,
  type MockStorage,
} from './models.js'
import type { MockRepositoryContext } from './repository-access.js'
import { activityId } from './activity-grouping.js'

const storageKey = 'xi.mock.sessions'
export type NewSessionEvent = Pick<StoredEvent, 'runId' | 'kind' | 'text'> &
  Partial<Pick<StoredEvent, 'repository' | 'detail' | 'toolCallId' | 'toolState'>>

type Listener = (event: StoredEvent) => void
type SummaryListener = (runId: string | null) => void
type StoredSessionSnapshot = StoredSnapshot & MockRepositoryContext & { updatedAt?: string }

type SavedSession = Omit<StoredSessionSnapshot, 'policy'> & { policy?: Partial<StoredPolicy> }

function restorePolicy(saved?: Partial<StoredPolicy>): StoredPolicy {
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
  private summaryListeners = new Map<string, Set<SummaryListener>>()

  constructor(private readonly storage: MockStorage) {
    const saved = this.storage.getItem(storageKey)
    if (!saved) return
    for (const detail of JSON.parse(saved) as SavedSession[]) {
      const runs = detail.runs.map((run): StoredRun => ({
        ...run,
        followUps: run.followUps ?? [],
        model_profile: run.model_profile ?? 'medium',
        status: runInProgress(run) ? 'interrupted' : run.status,
      }))
      const events: StoredEvent[] = []
      for (const event of detail.events) {
        events.push({
          ...event,
          activityId: event.activityId ?? activityId(event, events),
        })
      }
      const updatedAt =
        detail.updatedAt ??
        detail.events.at(-1)?.observedAt ??
        runs.at(-1)?.createdAt ??
        detail.session.createdAt
      this.details.set(detail.session.id, {
        ...detail,
        events,
        policy: restorePolicy(detail.policy),
        runs,
        updatedAt,
      })
    }
    this.save()
  }

  private save() {
    this.storage.setItem(storageKey, JSON.stringify([...this.details.values()]))
  }

  all() {
    return this.details.values()
  }

  find(id: string) {
    return this.details.get(id)
  }

  put(detail: StoredSessionSnapshot) {
    const previous = this.details.get(detail.session.id)
    const changed =
      !previous ||
      previous.session.title !== detail.session.title ||
      previous.policy.session !== detail.policy.session ||
      previous.events !== detail.events
    const updatedAt = changed ? new Date().toISOString() : previous.updatedAt
    this.details.set(detail.session.id, { ...detail, updatedAt })
    this.save()
  }

  remove(id: string) {
    this.details.delete(id)
    this.save()
  }

  get(id: string) {
    const detail = this.details.get(id)
    if (!detail) throw new HttpError(404, 'Session not found.')
    return detail
  }

  record(id: string, input: NewSessionEvent, runs?: readonly StoredRun[]) {
    const state = this.get(id)
    const event: StoredEvent = {
      repository: null,
      detail: null,
      ...input,
      id: (state.events.at(-1)?.id ?? 0) + 1,
      observedAt: new Date().toISOString(),
    }
    event.activityId = activityId(event, state.events)
    this.put({ ...state, runs: runs ?? state.runs, events: [...state.events, event] })
    for (const listener of this.listeners.get(id) ?? []) listener(event)
  }

  summaryUpdated(id: string, runId: string | null) {
    for (const listener of this.summaryListeners.get(id) ?? []) listener(runId)
  }

  subscribe(
    id: string,
    after: number,
    listener: Listener,
    onOpen?: () => void,
    onSummaryUpdated?: SummaryListener,
  ) {
    const listeners = this.listeners.get(id) ?? new Set<Listener>()
    this.listeners.set(id, listeners)
    listeners.add(listener)
    const summaryListeners = this.summaryListeners.get(id) ?? new Set<SummaryListener>()
    if (onSummaryUpdated) {
      summaryListeners.add(onSummaryUpdated)
      this.summaryListeners.set(id, summaryListeners)
    }
    onOpen?.()
    for (const event of this.get(id).events) if (event.id > after) listener(event)
    return () => {
      listeners.delete(listener)
      if (onSummaryUpdated) summaryListeners.delete(onSummaryUpdated)
      if (!summaryListeners.size) this.summaryListeners.delete(id)
      if (!listeners.size) this.listeners.delete(id)
    }
  }
}
