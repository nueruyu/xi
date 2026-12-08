export interface ModelUsage {
  readonly unmeasuredRequests: number
  readonly requests: number
  readonly inputTokens: number
  readonly outputTokens: number
  readonly cacheReadTokens: number
  readonly cacheWriteTokens: number
  readonly reasoningTokens: number
  readonly costUsd: number | null
  readonly costIncomplete?: boolean
  readonly usageIncomplete?: boolean
}

export interface UsageBreakdown {
  readonly total: ModelUsage
  readonly byPurpose: Readonly<Record<string, ModelUsage>>
}

export interface AgentMetrics {
  readonly toolCalls: number
  readonly peakContextWindowUsed?: number | null
  readonly historyTokensEstimate?: number | null
}

export interface SessionUsage {
  readonly recorded?: UsageBreakdown
  readonly missingRuns: number
  readonly metrics?: AgentMetrics
}
