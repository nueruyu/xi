import type { components } from '@xi/api-client'
import type { ModelUsage, Run, SessionUsage, UsageTotals } from '@/domain/run'
import type { HistoryRecord } from '@/domain/history'
import type { Session } from '@/domain/session'

type ApiSchemas = components['schemas']

function toUsage(dto: ApiSchemas['ModelUsage']): ModelUsage {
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
    costIncomplete: dto.cost_incomplete,
    usageIncomplete: dto.usage_incomplete,
  }
}

function toUsageTotals(
  dto: ApiSchemas['ModelUsage'],
  purposes?: Record<string, ApiSchemas['ModelUsage']> | null,
): UsageTotals {
  return {
    ...toUsage(dto),
    byPurpose: purposes
      ? Object.fromEntries(
          Object.entries(purposes).map(([purpose, usage]) => [purpose, toUsage(usage)]),
        )
      : undefined,
  }
}

export function toSessionUsage(dto?: ApiSchemas['SessionUsage'] | null): SessionUsage | undefined {
  if (!dto) return undefined
  return {
    recorded: dto.recorded ? toUsageTotals(dto.recorded, dto.usage_by_purpose) : undefined,
    missingRuns: dto.missing_runs,
  }
}

export function toSession(dto: ApiSchemas['SessionDTO']): Session {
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
    usage: dto.usage ? toUsageTotals(dto.usage, dto.usage_by_purpose) : undefined,
    status: dto.status,
    createdAt: dto.created_at,
  }
}

export function toHistoryRecord(dto: ApiSchemas['SessionTimelineEntryDTO']): HistoryRecord {
  return {
    id: dto.id,
    activityId: dto.activity_id ?? undefined,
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
