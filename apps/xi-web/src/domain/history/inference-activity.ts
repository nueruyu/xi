import type { RunStatus } from '@/domain/run'
import { isInferenceActivity, type RunHistory, type RunHistoryRecord } from './run-history'

export type InferenceState = 'running' | 'completed' | 'failed' | 'cancelled' | 'interrupted'

export interface InferenceActivity {
  state: InferenceState
  startedAt: number | null
  finishedAt: number | null
  durationMs: number | null
}

function timestamp(value: string | null | undefined) {
  const parsed = Date.parse(value ?? '')
  return Number.isFinite(parsed) ? parsed : null
}

function inferenceState(outcome: string | undefined, status: RunStatus): InferenceState {
  if (outcome === 'completed' || outcome === 'failed' || outcome === 'cancelled') return outcome
  if (outcome === undefined && (status === 'running' || status === 'stopping')) return 'running'
  return 'interrupted'
}

export function inferenceActivity(
  records: RunHistory,
  status: RunStatus,
): InferenceActivity | null {
  const started = records.find(({ kind }) => kind === 'inference_started')
  if (!started) return null
  const finished = records.find(({ kind }) => kind === 'inference_finished')
  const startedAt = timestamp(started.observedAt)
  const finishedAt = timestamp(finished?.observedAt)
  let durationMs: number | null = null
  if (startedAt !== null && finishedAt !== null) durationMs = Math.max(0, finishedAt - startedAt)
  return {
    state: inferenceState(finished?.text, status),
    startedAt,
    finishedAt,
    durationMs,
  }
}

export function modelRequests(records: RunHistory, status: RunStatus) {
  const lifecycles = new Map<number, RunHistoryRecord[]>()
  for (const record of records) {
    if (!isInferenceActivity(record) || record.modelRequestId === undefined) continue
    const group = lifecycles.get(record.modelRequestId)
    if (group) group.push(record)
    else lifecycles.set(record.modelRequestId, [record])
  }
  const requests = new Map<number, InferenceActivity>()
  for (const [id, events] of lifecycles) {
    const inference = inferenceActivity(events, status)
    if (inference) requests.set(id, inference)
  }
  return requests
}
