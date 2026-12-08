import { renderToStaticMarkup } from 'react-dom/server'
import { expect, it } from 'vitest'
import { UsageDetails } from '@/presentation/sessions/model-usage'
import type { AgentMetrics, ModelUsage, UsageBreakdown } from '@/domain/run'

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
  const view = renderToStaticMarkup(
    <UsageDetails scope="Run" runId="r" usage={usage} metrics={metrics} />,
  )
  expect(view).toContain('Run cost · $0.000003')
  expect(view).toContain('<dt>Total tokens</dt><dd>40</dd>')
  expect(view).toContain('<dt>Peak context window</dt><dd>12.5%</dd>')
  expect(view).toContain('<dt>History tokens (estimated)</dt><dd>250</dd>')
  expect(view).toContain('estimated from model responses')
})

it('distinguishes a zero price from a session with missing usage', () => {
  expect(
    renderToStaticMarkup(
      <UsageDetails scope="Run" runId="r" usage={{ ...usage, total: { ...total, costUsd: 0 } }} />,
    ),
  ).toContain('$0.00')
  const partial = renderToStaticMarkup(
    <UsageDetails
      scope="Session"
      usage={{ ...usage, total: { ...total, costUsd: null } }}
      missing={1}
    />,
  )
  expect(partial).toContain('Session cost · Unavailable')
  expect(partial).toContain('Usage missing for 1 run.')
})

it('shows summarization usage as included in the total', () => {
  const view = renderToStaticMarkup(
    <UsageDetails
      scope="Run"
      runId="r"
      usage={{
        ...usage,
        byPurpose: { run_summary: { ...total, inputTokens: 7, outputTokens: 3 } },
      }}
    />,
  )
  expect(view).toContain('<dt>Total tokens</dt><dd>40</dd>')
  expect(view).toContain('<dt>Run summary tokens (included)</dt><dd>10</dd>')
  expect(view).toContain('<dt>Run summary cost (included)</dt><dd>$0.000003</dd>')
})

it('retains measured costs and counts without marking tool metrics partial', () => {
  const view = renderToStaticMarkup(
    <UsageDetails
      scope="Run"
      runId="r"
      usage={{ ...usage, total: { ...total, costIncomplete: true, usageIncomplete: true } }}
      metrics={metrics}
    />,
  )
  expect(view).toContain('Run cost · $0.000003 (partial)')
  expect(view).toContain('<dt>Total tokens</dt><dd>40 (partial)</dd>')
  expect(view).toContain('<dt>Successful tool calls</dt><dd>1</dd>')
  expect(view).toContain('Some usage is unavailable.')
})
