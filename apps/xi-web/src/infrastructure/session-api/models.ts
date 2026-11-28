import type { FollowUp, Run, RunStatus } from '@/domain/run'
import type { Activity } from '@/domain/history'
import type { PublicationProposal } from '@/domain/publication'
import type { Session, SessionWorkState } from '@/domain/session'

export interface SessionDTO {
  id: string
  environment_id: string
  environment_name: string
  repositories: string[]
  title: string
  created_at: string
  deleting: boolean
}

export interface SessionListItemDTO extends SessionDTO {
  work_state: SessionWorkState | null
  queued_runs: number
  last_event_id?: number
}

export interface RunDTO {
  id: string
  prompt: string
  prompt_ref?: string
  follow_ups: (Pick<FollowUp, 'id' | 'prompt' | 'delivered'> & { prompt_ref?: string })[]
  status: RunStatus
  created_at: string
}

export interface RunEventDTO {
  id: number
  run_id: string
  kind: string
  text: string
  text_deferred?: boolean
  detail_deferred?: boolean
  tool_call_id?: string | null
  observed_at?: string | null
  detail: string | null
  repository: string | null
}

export function toSession(dto: SessionDTO): Session {
  return {
    id: dto.id,
    environmentId: dto.environment_id,
    environmentName: dto.environment_name,
    repositories: dto.repositories,
    title: dto.title,
    createdAt: dto.created_at,
    deleting: dto.deleting,
  }
}

export function toRun(dto: RunDTO): Run {
  return {
    id: dto.id,
    prompt: dto.prompt,
    promptRef: dto.prompt_ref,
    followUps: dto.follow_ups.map((f) => ({
      id: f.id,
      prompt: f.prompt,
      delivered: f.delivered,
      promptRef: f.prompt_ref,
    })),
    status: dto.status,
    createdAt: dto.created_at,
  }
}

export function toActivity(dto: RunEventDTO): Activity {
  return {
    id: dto.id,
    runId: dto.run_id,
    kind: dto.kind,
    text: dto.text,
    textDeferred: dto.text_deferred,
    toolCallId: dto.tool_call_id,
    detailDeferred: dto.detail_deferred,
    observedAt: dto.observed_at,
    detail: dto.detail,
    repository: dto.repository,
  }
}

export interface ProposalDTO extends Omit<PublicationProposal, 'runId' | 'baseBranch'> {
  can_grant?: boolean
  run_id: string
  base_branch: string | null
}
