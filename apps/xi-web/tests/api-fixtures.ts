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
  return {
    id,
    status,
    model_profile: 'medium',
    prompt: id,
    follow_ups: [],
    created_at: wireSession.created_at,
  }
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

export function wireRunPage<
  S,
  R extends { id: string; status: string },
  E extends { id: number; run_id: string },
>(session: S, runs: readonly R[], events: readonly E[], query?: URLSearchParams) {
  const direction = query?.get('run_page') ?? 'latest'
  const anchor = runs.findIndex((run) => run.id === query?.get('run_anchor'))
  const start =
    direction === 'before'
      ? Math.max(0, anchor - 50)
      : direction === 'at'
        ? anchor
        : direction === 'after'
          ? anchor + 1
          : Math.max(0, runs.length - 50)
  const end = direction === 'before' ? anchor : start + 50
  const page = runs.slice(start, end)
  const ids = new Set(page.map((run) => run.id))
  const active = runs.find((run) => run.status === 'running' || run.status === 'stopping')
  return {
    session,
    runs: page,
    events: events.filter((event) => ids.has(event.run_id)),
    run_page_start: {
      covered_run_ids: [...ids],
      live_resume_cursor: direction === 'latest' ? (events.at(-1)?.id ?? 0) : 0,
    },
    run_page_info: {
      first_run_number: start + 1,
      total_runs: runs.length,
      active_run_id: active?.id ?? null,
      active_status: active?.status ?? null,
      queued_runs: runs.filter((run) => run.status === 'queued').length,
    },
  }
}
