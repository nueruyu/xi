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
}

export interface SessionUsage {
  readonly recorded?: ModelUsage
  readonly missingRuns: number
}
