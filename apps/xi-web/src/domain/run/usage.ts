export interface ModelUsage {
  readonly unmeasuredRequests: number
  readonly requests: number
  readonly toolCalls: number
  readonly inputTokens: number
  readonly outputTokens: number
  readonly cacheReadTokens: number
  readonly cacheWriteTokens: number
  readonly reasoningTokens: number
  readonly costUsd: number | null
  readonly peakContextWindowUsed?: number | null
  readonly historyTokensEstimate?: number | null
  readonly costIncomplete?: boolean
  readonly usageIncomplete?: boolean
}

export interface UsageTotals extends ModelUsage {
  readonly byPurpose?: Readonly<Record<string, ModelUsage>>
}

export interface SessionUsage {
  readonly recorded?: UsageTotals
  readonly missingRuns: number
}
