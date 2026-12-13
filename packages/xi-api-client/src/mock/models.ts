import type { ApiSchemas } from '../api.js'

// The simulator keeps the existing camel-case localStorage format. Only its API
// methods and event listeners expose wire types.
export type StoredSession = Omit<
  ApiSchemas['SessionDTO'],
  'environment_id' | 'environment_name' | 'created_at' | 'summary_title'
> & {
  environmentId: string
  environmentName: string
  createdAt: string
  managedTargets?: ApiSchemas['ManagedTargetDTO'][]
}

export type StoredPolicy = Omit<ApiSchemas['SessionPolicyDTO'], 'inherited_https_hosts'> & {
  inheritedHosts: string[]
}

type StoredUsage = {
  requests: number
  unmeasuredRequests?: number
  toolCalls: number
  inputTokens: number
  outputTokens: number
  cacheReadTokens: number
  cacheWriteTokens: number
  reasoningTokens: number
  costUsd: number | null
  peakContextWindowUsed?: number | null
  historyTokensEstimate?: number | null
}

type StoredSessionUsage = { recorded?: StoredUsage; missingRuns: number }
type StoredFollowUp = Omit<ApiSchemas['FollowUpDTO'], 'prompt_ref'> & { promptRef?: string }
export type StoredRun = Omit<
  ApiSchemas['RunDTO'],
  'created_at' | 'follow_ups' | 'prompt_ref' | 'usage' | 'metrics' | 'summary'
> & {
  createdAt: string
  followUps: StoredFollowUp[]
  summary?: ApiSchemas['RunSummaryDTO']
  promptRef?: string
  usage?: StoredUsage | null
}

export type StoredEvent = Pick<
  ApiSchemas['SessionTimelineEntryDTO'],
  'id' | 'kind' | 'text' | 'detail' | 'repository'
> & {
  runId: string
  activityId?: number
  modelRequestId?: number
  textDeferred?: boolean
  detailDeferred?: boolean
  toolCallId?: string | null
  toolState?: ApiSchemas['SessionTimelineEntryDTO']['tool_state']
  observedAt?: string | null
}

export type StoredPublication = Omit<
  ApiSchemas['PublicationProposalDTO'],
  'can_grant' | 'run_id' | 'base_branch'
> & {
  canGrant?: boolean
  runId: string
  baseBranch: string | null
}

export interface StoredSnapshot {
  session: StoredSession
  runs: readonly StoredRun[]
  events: readonly StoredEvent[]
  remoteHeads: Record<string, string>
  sessionUsage?: StoredSessionUsage | null
  summary?: ApiSchemas['SessionSummaryDTO']
}

export type StoredSessionSnapshot = StoredSnapshot & {
  policy: StoredPolicy
  updatedAt?: string
}

export type MockStorage = Pick<Storage, 'getItem' | 'setItem'>

export function managedTargets(session: StoredSession): ApiSchemas['ManagedTargetDTO'][] {
  return (
    session.managedTargets ??
    session.repositories.map((repository) => ({
      repository,
      branch: 'xi/session-' + session.id,
    }))
  )
}

export function runInProgress(run: StoredRun) {
  return run.status === 'running' || run.status === 'stopping'
}

export function runIsActive(run: StoredRun) {
  return run.status === 'queued' || runInProgress(run)
}

export function sessionDto(
  {
    environmentId,
    environmentName,
    createdAt,
    managedTargets: _managedTargets,
    ...session
  }: StoredSession,
  summary?: StoredSnapshot['summary'],
): ApiSchemas['SessionDTO'] {
  return {
    ...session,
    environment_id: environmentId,
    environment_name: environmentName,
    summary_title: summary?.title ?? null,
    created_at: createdAt,
  }
}

export function policyDto({
  inheritedHosts,
  ...policy
}: StoredPolicy): ApiSchemas['SessionPolicyDTO'] {
  return { ...policy, inherited_https_hosts: inheritedHosts }
}

function usageDto(usage: StoredUsage): ApiSchemas['ModelUsage'] {
  return {
    requests: usage.requests,
    unmeasured_requests: usage.unmeasuredRequests,
    input_tokens: usage.inputTokens,
    output_tokens: usage.outputTokens,
    cache_read_tokens: usage.cacheReadTokens,
    cache_write_tokens: usage.cacheWriteTokens,
    reasoning_tokens: usage.reasoningTokens,
    cost_usd: usage.costUsd === null ? null : String(usage.costUsd),
  }
}

function usageBreakdownDto(usage: StoredUsage): ApiSchemas['UsageBreakdown'] {
  const total = usageDto(usage)
  return { total, by_purpose: { execution: total } }
}

function metricsDto(usage?: StoredUsage | null): ApiSchemas['AgentMetrics'] | null {
  return usage
    ? {
        tool_calls: usage.toolCalls,
        peak_context_window_used: usage.peakContextWindowUsed,
        history_tokens_estimate: usage.historyTokensEstimate,
      }
    : null
}

export function sessionUsageDto(
  usage: StoredSessionUsage | null | undefined,
): ApiSchemas['SessionUsage'] | null {
  return usage
    ? {
        recorded: usage.recorded ? usageBreakdownDto(usage.recorded) : null,
        metrics: metricsDto(usage.recorded),
        missing_runs: usage.missingRuns,
      }
    : null
}

export function runDto({
  createdAt,
  followUps,
  promptRef,
  usage,
  summary: _summary,
  ...run
}: StoredRun): ApiSchemas['RunDTO'] {
  return {
    ...run,
    created_at: createdAt,
    prompt_ref: promptRef,
    usage: usage ? usageBreakdownDto(usage) : null,
    metrics: metricsDto(usage),
    follow_ups: followUps.map(({ promptRef, ...input }) => ({ ...input, prompt_ref: promptRef })),
  }
}

export function eventDto({
  runId,
  activityId,
  modelRequestId,
  observedAt,
  toolCallId,
  toolState,
  textDeferred,
  detailDeferred,
  ...event
}: StoredEvent): ApiSchemas['SessionTimelineEntryDTO'] {
  return {
    ...event,
    run_id: runId,
    activity_id: activityId,
    model_request_id: modelRequestId,
    observed_at: observedAt,
    tool_call_id: toolCallId,
    tool_execution_id: event.kind === 'tool_call' && toolCallId ? String(event.id) : undefined,
    tool_state: toolState,
    text_deferred: textDeferred,
    detail_deferred: detailDeferred,
  }
}

export function publicationDto({
  runId,
  baseBranch,
  canGrant,
  ...proposal
}: StoredPublication): ApiSchemas['PublicationProposalDTO'] {
  return { ...proposal, run_id: runId, base_branch: baseBranch, can_grant: canGrant }
}
