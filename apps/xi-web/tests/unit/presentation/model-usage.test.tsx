// @vitest-environment jsdom

import { cleanup, render } from '@testing-library/react'
import { afterEach, expect, it } from 'vitest'
import { UsageDetails } from '@/presentation/sessions/model-usage'
import type { AgentMetrics, ModelUsage, UsageBreakdown } from '@/domain/run'

afterEach(cleanup)

const total: ModelUsage = {
  requests: 2,
  unmeasuredRequests: 0,
  inputTokens: 30,
  outputTokens: 10,
  cacheReadTokens: 8,
  cacheWriteTokens: 2,
  reasoningTokens: 4,
  costUsd: 0.000003,
}
const usage: UsageBreakdown = { total, byPurpose: { execution: total } }
const metrics: AgentMetrics = {
  toolCalls: 1,
  peakContextWindowUsed: 0.125,
  historyTokensEstimate: 250,
}

it('shows fractional USD and independent agent metrics', () => {
  const { getByText } = render(
    <UsageDetails scope="Run" runId="r" usage={usage} metrics={metrics} />,
  )
  expect(getByText('Run cost · $0.000003')).toBeTruthy()
  expect(getByText('Total tokens')).toBeTruthy()
  expect(getByText('40')).toBeTruthy()
  expect(getByText('12.5%')).toBeTruthy()
  expect(getByText('250')).toBeTruthy()
})

it('distinguishes a zero price from a session with missing usage', () => {
  const free = { ...total, costUsd: 0 }
  const { getByText, rerender } = render(
    <UsageDetails scope="Run" runId="r" usage={{ total: free, byPurpose: { execution: free } }} />,
  )
  expect(getByText('Run cost · $0.00')).toBeTruthy()
  rerender(<UsageDetails scope="Session" missing={1} />)
  expect(getByText('Session cost · Unavailable')).toBeTruthy()
  expect(getByText('Usage missing for 1 run.')).toBeTruthy()
})

it('shows summarization usage as included in the total', () => {
  const execution = {
    ...total,
    requests: 1,
    inputTokens: 22,
    outputTokens: 7,
    costUsd: 0.000002,
  }
  const summary = {
    ...total,
    requests: 1,
    inputTokens: 8,
    outputTokens: 3,
    cacheReadTokens: 0,
    cacheWriteTokens: 0,
    reasoningTokens: 0,
    costUsd: 0.000001,
  }
  const { getByText } = render(
    <UsageDetails
      scope="Run"
      runId="r"
      usage={{ total, byPurpose: { execution, run_summary: summary } }}
    />,
  )
  expect(getByText('Run cost · $0.000003')).toBeTruthy()
  expect(getByText('40')).toBeTruthy()
  expect(getByText('Run summary tokens (included)')).toBeTruthy()
  expect(getByText('11')).toBeTruthy()
  expect(getByText('$0.000001')).toBeTruthy()
})

it('retains measured costs and counts without marking tool metrics partial', () => {
  const partial = { ...total, costIncomplete: true, usageIncomplete: true }
  const { getByText } = render(
    <UsageDetails
      scope="Run"
      runId="r"
      usage={{ total: partial, byPurpose: { execution: partial } }}
      metrics={metrics}
    />,
  )
  expect(getByText('Run cost · $0.000003 (partial)')).toBeTruthy()
  expect(getByText('40 (partial)')).toBeTruthy()
  expect(getByText('Successful tool calls')).toBeTruthy()
  expect(getByText('1')).toBeTruthy()
})
