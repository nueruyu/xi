import type { components } from '@xi/api-client'
import type { AgentMetrics, ModelUsage, Run, SessionUsage, UsageBreakdown } from '@/domain/run'
import type { HistoryRecord } from '@/domain/history'
import type { Session } from '@/domain/session'

type ApiSchemas = components['schemas']

function toUsage(dto: ApiSchemas['ModelUsage']): ModelUsage {
  return {
    requests: dto.requests,
    unmeasuredRequests: dto.unmeasured_requests ?? 0,
    inputTokens: dto.input_tokens,
    outputTokens: dto.output_tokens,
    cacheReadTokens: dto.cache_read_tokens,
    cacheWriteTokens: dto.cache_write_tokens,
    reasoningTokens: dto.reasoning_tokens,
    costUsd: dto.cost_usd === null ? null : Number(dto.cost_usd),
    costIncomplete: dto.cost_incomplete,
    usageIncomplete: dto.usage_incomplete,
  }
}

function toUsageBreakdown(dto: ApiSchemas['UsageBreakdown']): UsageBreakdown {
  return {
    total: toUsage(dto.total),
    byPurpose: Object.fromEntries(
      Object.entries(dto.by_purpose).map(([purpose, usage]) => [purpose, toUsage(usage)]),
    ),
  }
}

function toMetrics(dto?: ApiSchemas['AgentMetrics'] | null): AgentMetrics | undefined {
  if (!dto) return undefined
  return {
    toolCalls: dto.tool_calls,
    peakContextWindowUsed: dto.peak_context_window_used,
    historyTokensEstimate: dto.history_tokens_estimate,
  }
}

export function toSessionUsage(dto?: ApiSchemas['SessionUsage'] | null): SessionUsage | undefined {
  if (!dto) return undefined
  return {
    recorded: dto.recorded ? toUsageBreakdown(dto.recorded) : undefined,
    missingRuns: dto.missing_runs,
    metrics: toMetrics(dto.metrics),
  }
}

export function toSession(dto: ApiSchemas['SessionDTO']): Session {
  return {
    id: dto.id,
    environmentId: dto.environment_id,
    environmentName: dto.environment_name,
    repositories: dto.repositories,
    title: dto.title ?? dto.summary_title ?? 'New session',
    storedTitle: dto.title,
    summaryTitle: dto.summary_title ?? null,
    createdAt: dto.created_at,
    deleting: dto.deleting,
  }
}

export function toRun(dto: ApiSchemas['RunDTO']): Run {
  return {
    id: dto.id,
    prompt: dto.prompt,
    promptRef: dto.prompt_ref ?? undefined,
    followUps: dto.follow_ups.map((f) => ({
      id: f.id,
      prompt: f.prompt,
      delivered: f.delivered,
      promptRef: f.prompt_ref ?? undefined,
    })),
    usage: dto.usage ? toUsageBreakdown(dto.usage) : undefined,
    metrics: toMetrics(dto.metrics),
    status: dto.status,
    modelProfile: dto.model_profile,
    createdAt: dto.created_at,
  }
}

export function toHistoryRecord(dto: ApiSchemas['SessionTimelineEntryDTO']): HistoryRecord {
  return {
    id: dto.id,
    activityId: dto.activity_id ?? undefined,
    modelRequestId: dto.model_request_id ?? undefined,
    outputId: dto.output_id ?? undefined,
    runId: dto.run_id,
    kind: dto.kind,
    text: dto.text,
    textDeferred: dto.text_deferred,
    toolCallId: dto.tool_call_id,
    toolExecutionId: dto.tool_execution_id,
    toolState: dto.tool_state ?? undefined,
    detailDeferred: dto.detail_deferred,
    observedAt: dto.observed_at,
    detail: dto.detail,
    repository: dto.repository,
  }
}
