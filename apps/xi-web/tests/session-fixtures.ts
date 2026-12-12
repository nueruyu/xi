import type { Session } from '@/domain/session'
import type { Run, RunStatus } from '@/domain/run'
import type { HistoryRecord } from '@/domain/history'

export const session: Session = {
  id: 's',
  title: 'Session',
  storedTitle: 'Session',
  summaryTitle: null,
  environmentId: 'env',
  environmentName: 'Tools',
  repositories: ['example/xi'],
  createdAt: 'today',
  deleting: false,
}

export function run(id: string, status: RunStatus): Run {
  return { id, status, modelProfile: 'medium', prompt: id, followUps: [], createdAt: 'today' }
}

export function activity(id: number, kind: string): HistoryRecord {
  return { id, kind, runId: 'r', text: kind, detail: null, repository: null }
}
