import { renderToStaticMarkup } from 'react-dom/server'
import { expect, it } from 'vitest'
import { UsageDetails } from '@/presentation/sessions/model-usage'
import type { ModelUsage } from '@/domain/run'

const usage: ModelUsage = {
  requests: 2,
  unmeasuredRequests: 0,
  toolCalls: 1,
  inputTokens: 30,
  outputTokens: 10,
  cacheReadTokens: 8,
  cacheWriteTokens: 2,
  reasoningTokens: 4,
  costUsd: 0.000003,
  peakContextWindowUsed: 0.125,
  historyTokensEstimate: 250,
}

it('shows fractional USD and counts cache and reasoning tokens within the total', () => {
  const view = renderToStaticMarkup(<UsageDetails scope="Run" runId="r" usage={usage} />)
  expect(view).toContain('Run cost · $0.000003')
  expect(view).toContain('<dt>Total tokens</dt><dd>40</dd>')
  expect(view).toContain('<dt>Peak context window</dt><dd>12.5%</dd>')
  expect(view).toContain('<dt>History tokens (estimated)</dt><dd>250</dd>')
  expect(view).toContain('estimated from model responses')
})

it('distinguishes a zero price from a session with missing usage', () => {
  expect(
    renderToStaticMarkup(<UsageDetails scope="Run" runId="r" usage={{ ...usage, costUsd: 0 }} />),
  ).toContain('$0.00')
  const partial = renderToStaticMarkup(
    <UsageDetails scope="Session" usage={{ ...usage, costUsd: null }} missing={1} />,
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
        byPurpose: { run_summary: { ...usage, inputTokens: 7, outputTokens: 3 } },
      }}
    />,
  )
  expect(view).toContain('<dt>Total tokens</dt><dd>40</dd>')
  expect(view).toContain('<dt>Run summary tokens (included)</dt><dd>10</dd>')
  expect(view).toContain('<dt>Run summary cost (included)</dt><dd>$0.000003</dd>')
})

it('retains measured costs and token counts when usage is incomplete', () => {
  const view = renderToStaticMarkup(
    <UsageDetails
      scope="Run"
      runId="r"
      usage={{ ...usage, costIncomplete: true, usageIncomplete: true }}
    />,
  )
  expect(view).toContain('Run cost · $0.000003 (partial)')
  expect(view).toContain('<dt>Total tokens</dt><dd>40 (partial)</dd>')
  expect(view).toContain('Some usage is unavailable.')
})
