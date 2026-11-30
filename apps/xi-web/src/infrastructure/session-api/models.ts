import type { FollowUp, Run, RunStatus, SessionUsage, ModelUsage } from '@/domain/run'
import type { Activity, ToolExecutionState } from '@/domain/history'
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

interface ModelUsageDTO {
  unmeasured_requests?: number
  requests: number
  tool_calls: number
  input_tokens: number
  output_tokens: number
  cache_read_tokens: number
  cache_write_tokens: number
  reasoning_tokens: number
  cost_usd: string | null
  peak_context_window_used?: number | null
  history_tokens_estimate?: number | null
}

function toUsage(dto: ModelUsageDTO): ModelUsage {
  return {
    requests: dto.requests,
    unmeasuredRequests: dto.unmeasured_requests ?? 0,
    toolCalls: dto.tool_calls,
    inputTokens: dto.input_tokens,
    outputTokens: dto.output_tokens,
    cacheReadTokens: dto.cache_read_tokens,
    cacheWriteTokens: dto.cache_write_tokens,
    reasoningTokens: dto.reasoning_tokens,
    costUsd: dto.cost_usd === null ? null : Number(dto.cost_usd),
    peakContextWindowUsed: dto.peak_context_window_used,
    historyTokensEstimate: dto.history_tokens_estimate,
  }
}

export interface SessionUsageDTO {
  recorded: ModelUsageDTO | null
  missing_runs: number
}

export function toSessionUsage(dto?: SessionUsageDTO): SessionUsage | undefined {
  return (
    dto && {
      recorded: dto.recorded ? toUsage(dto.recorded) : undefined,
      missingRuns: dto.missing_runs,
    }
  )
}

export interface RunDTO {
  usage?: ModelUsageDTO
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
  tool_state?: ToolExecutionState | null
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
    usage: dto.usage && toUsage(dto.usage),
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
    toolState: dto.tool_state ?? undefined,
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
