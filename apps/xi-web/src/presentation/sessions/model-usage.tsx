import { UsageDisclosure, UsagePanel, UsageMetrics } from 'coding-agent-ui'
import type { AgentMetrics, ModelUsage, UsageBreakdown } from '@/domain/run'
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
  metrics,
  missing = 0,
  runId,
}: ({ scope: 'Session'; runId?: never } | { scope: 'Run'; runId: string }) & {
  usage?: UsageBreakdown
  metrics?: AgentMetrics
  missing?: number
}) {
  const foldout = useHistoryFoldout(
    scope === 'Run' ? `usage-${runId}` : 'session-usage',
    scope === 'Session',
  )
  return (
    <UsageDisclosure {...foldout} summary={`${scope} cost · ${formatCost(usage?.total)}`}>
      <UsageContent usage={usage} metrics={metrics} missing={missing} estimateLabel />
    </UsageDisclosure>
  )
}

export function SessionUsage({
  usage,
  metrics,
  missing,
}: {
  usage?: UsageBreakdown
  metrics?: AgentMetrics
  missing?: number
}) {
  return (
    <UsagePanel
      label="Session usage"
      costTitle="Estimated model cost (USD)"
      cost={formatCost(usage?.total)}
    >
      <UsageContent usage={usage} metrics={metrics} missing={missing} />
    </UsagePanel>
  )
}

function formatCost(usage?: ModelUsage) {
  const price = usage?.costUsd
  if (price == null) return 'Unavailable'
  const amount = price > 0 && price < 1e-8 ? '< $0.00000001' : dollars.format(price)
  return usage?.costIncomplete ? `${amount} (partial)` : amount
}

function formatUsageCount(value: number, incomplete?: boolean) {
  if (!incomplete) return value
  return value ? `${count.format(value)} (partial)` : 'Unavailable'
}

const purposeLabels: Readonly<Record<string, string>> = {
  execution: 'Agent execution',
  run_summary: 'Run summary',
  session_summary: 'Session summary',
}

function purposeRows(usage: UsageBreakdown): (readonly [string, string | number])[] {
  const purposes = Object.entries(usage.byPurpose)
  if (purposes.length === 1 && purposes[0][0] === 'execution') return []
  return purposes.flatMap(([purpose, item]) => {
    const label = purposeLabels[purpose] ?? purpose.replaceAll('_', ' ')
    return [
      [
        `${label} tokens (included)`,
        formatUsageCount(item.inputTokens + item.outputTokens, item.usageIncomplete),
      ],
      [`${label} requests (included)`, formatUsageCount(item.requests, item.usageIncomplete)],
      [`${label} cost (included)`, formatCost(item)],
    ] as const
  })
}

function UsageContent({
  usage,
  metrics,
  missing = 0,
  estimateLabel = false,
}: {
  usage?: UsageBreakdown
  metrics?: AgentMetrics
  missing?: number
  estimateLabel?: boolean
}) {
  const total = usage?.total
  const peakContextWindow = metrics?.peakContextWindowUsed
  const historyTokensEstimate = metrics?.historyTokensEstimate
  const peakContextWindowPercent =
    peakContextWindow == null
      ? undefined
      : new Intl.NumberFormat('en-US', {
          style: 'percent',
          maximumFractionDigits: 1,
        }).format(peakContextWindow)
  const rows = [
    ...(total && usage
      ? ([
          [
            'Total tokens',
            formatUsageCount(total.inputTokens + total.outputTokens, total.usageIncomplete),
          ],
          ['Input tokens', formatUsageCount(total.inputTokens, total.usageIncomplete)],
          ['Output tokens', formatUsageCount(total.outputTokens, total.usageIncomplete)],
          ['Cache read tokens', formatUsageCount(total.cacheReadTokens, total.usageIncomplete)],
          ['Cache write tokens', formatUsageCount(total.cacheWriteTokens, total.usageIncomplete)],
          ['Reasoning tokens', formatUsageCount(total.reasoningTokens, total.usageIncomplete)],
          ['Model requests', formatUsageCount(total.requests, total.usageIncomplete)],
          ...purposeRows(usage),
        ] as const)
      : []),
    ...(metrics ? ([['Successful tool calls', metrics.toolCalls]] as const) : []),
    ...(historyTokensEstimate == null
      ? []
      : ([['History tokens (estimated)', historyTokensEstimate]] as const)),
    ...(peakContextWindowPercent === undefined
      ? []
      : ([['Peak context window', peakContextWindowPercent]] as const)),
  ]
  return (
    <UsageMetrics
      title={estimateLabel ? 'Estimated model cost (USD)' : undefined}
      rows={rows.map(([label, value]) => [
        label,
        typeof value === 'number' ? count.format(value) : value,
      ])}
    >
      {!total && <p>No model usage recorded.</p>}
      {total && total.unmeasuredRequests > 0 && (
        <p>
          The provider omitted token counts for {count.format(total.unmeasuredRequests)} model
          request(s).
        </p>
      )}
      {total && (total.costIncomplete || total.costUsd == null) && (
        <p>Pricing is incomplete. Shown costs include only measured or estimated amounts.</p>
      )}
      {total?.usageIncomplete && (
        <p>Some usage is unavailable. Token and request counts include only known values.</p>
      )}
      {peakContextWindow != null && (
        <p>
          Peak context window is estimated from model responses and the model&apos;s known context
          limit.
        </p>
      )}
      {historyTokensEstimate != null && (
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
