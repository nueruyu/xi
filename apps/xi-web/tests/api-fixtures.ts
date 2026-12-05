import type { ApiSchemas } from '@xi/api-client'
import type { RunStatus } from '@/domain/run'

export const wireSession: ApiSchemas['SessionDTO'] = {
  id: 's',
  environment_id: 'e',
  environment_name: 'Lab',
  title: 'Session',
  repositories: ['example/one'],
  created_at: '2026-01-01T00:00:00Z',
  deleting: false,
}

export function wireRun(id: string, status: RunStatus): ApiSchemas['RunDTO'] {
  return { id, status, prompt: id, follow_ups: [], created_at: wireSession.created_at }
}

export function wireEvent(id: number, kind: string): ApiSchemas['SessionTimelineEntryDTO'] {
  return { id, kind, run_id: 'r', text: kind, repository: null, detail: null }
}

export const wireEnvironment: ApiSchemas['EnvironmentPayload'] = {
  id: 'e',
  name: 'Lab',
  repositories: ['example/one'],
  image: 'python:3.11',
  https_hosts: [],
  environment_policy: '',
  repository_policy: '',
}
