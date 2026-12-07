import { UsageDisclosure, UsagePanel, UsageMetrics } from 'coding-agent-ui'
import type { UsageTotals } from '@/domain/run'
import { useHistoryFoldout } from './history-foldouts'

const dollars = new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'USD',
  minimumFractionDigits: 2,
  maximumFractionDigits: 8,
})
const count = new Intl.NumberFormat('en-US')

export function UsageDetails({
  scope,
  usage,
  missing = 0,
  runId,
}: ({ scope: 'Session'; runId?: never } | { scope: 'Run'; runId: string }) & {
  usage?: UsageTotals
  missing?: number
}) {
  const foldout = useHistoryFoldout(
    scope === 'Run' ? `usage-${runId}` : 'session-usage',
    scope === 'Session',
  )
  return (
    <UsageDisclosure {...foldout} summary={`${scope} cost · ${formatCost(usage?.costUsd)}`}>
      <UsageBreakdown usage={usage} missing={missing} estimateLabel />
    </UsageDisclosure>
  )
}

export function SessionUsage({ usage, missing }: { usage?: UsageTotals; missing?: number }) {
  return (
    <UsagePanel
      label="Session usage"
      costTitle="Estimated model cost (USD)"
      cost={formatCost(usage?.costUsd)}
    >
      <UsageBreakdown usage={usage} missing={missing} />
    </UsagePanel>
  )
}

function formatCost(price?: number | null) {
  let amount = 'Unavailable'
  if (price != null) amount = price > 0 && price < 1e-8 ? '< $0.00000001' : dollars.format(price)
  return amount
}

function UsageBreakdown({
  usage,
  missing = 0,
  estimateLabel = false,
}: {
  usage?: UsageTotals
  missing?: number
  estimateLabel?: boolean
}) {
  const summaryUsage = usage?.summaryUsage
  const peakContextWindow = usage?.peakContextWindowUsed
  const historyTokensEstimate = usage?.historyTokensEstimate
  const peakContextWindowPercent =
    peakContextWindow == null
      ? undefined
      : new Intl.NumberFormat('en-US', {
          style: 'percent',
          maximumFractionDigits: 1,
        }).format(peakContextWindow)
  const rows =
    usage &&
    ([
      ['Total tokens', usage.inputTokens + usage.outputTokens],
      ['Input tokens', usage.inputTokens],
      ...(historyTokensEstimate == null
        ? []
        : [['History tokens (estimated)', historyTokensEstimate] as const]),
      ['Output tokens', usage.outputTokens],
      ['Cache read tokens', usage.cacheReadTokens],
      ['Cache write tokens', usage.cacheWriteTokens],
      ['Reasoning tokens', usage.reasoningTokens],
      ['Model requests', usage.requests],
      ...(summaryUsage
        ? ([
            ['Summary tokens (included)', summaryUsage.inputTokens + summaryUsage.outputTokens],
            ['Summary requests (included)', summaryUsage.requests],
            ['Summary cost (included)', formatCost(summaryUsage.costUsd)],
          ] as const)
        : []),
      ['Successful tool calls', usage.toolCalls],
      ...(peakContextWindowPercent === undefined
        ? []
        : [['Peak context window', peakContextWindowPercent] as const]),
    ] as const)
  return (
    <UsageMetrics
      title={estimateLabel ? 'Estimated model cost (USD)' : undefined}
      rows={rows?.map(([label, value]) => [
        label,
        typeof value === 'number' ? count.format(value) : value,
      ])}
    >
      {!usage && <p>No model usage recorded.</p>}
      {usage && usage.unmeasuredRequests > 0 && (
        <p>
          The provider omitted token counts for {count.format(usage.unmeasuredRequests)} model
          request(s).
        </p>
      )}
      {usage && usage.costUsd == null && <p>Pricing is incomplete.</p>}
      {summaryUsage && summaryUsage.costUsd == null && (
        <p>Some summarization measurements are unavailable.</p>
      )}
      {usage && peakContextWindow != null && (
        <p>
          Peak context window is estimated from model responses and the model&apos;s known context
          limit.
        </p>
      )}
      {usage && historyTokensEstimate != null && (
        <p>
          History tokens are a rough size-based estimate of model messages at the end of a run,
          distinct from cumulative input tokens.
        </p>
      )}
      {missing > 0 && (
        <p>
          Usage missing for {missing} {missing === 1 ? 'run' : 'runs'}.
        </p>
      )}
    </UsageMetrics>
  )
}
