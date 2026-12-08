import { UsageDisclosure, UsagePanel, UsageMetrics } from 'coding-agent-ui'
import type { ModelUsage, UsageTotals } from '@/domain/run'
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
    <UsageDisclosure {...foldout} summary={`${scope} cost · ${formatCost(usage)}`}>
      <UsageBreakdown usage={usage} missing={missing} estimateLabel />
    </UsageDisclosure>
  )
}

export function SessionUsage({ usage, missing }: { usage?: UsageTotals; missing?: number }) {
  return (
    <UsagePanel
      label="Session usage"
      costTitle="Estimated model cost (USD)"
      cost={formatCost(usage)}
    >
      <UsageBreakdown usage={usage} missing={missing} />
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
}

function purposeRows(usage: UsageTotals): (readonly [string, string | number])[] {
  const purposes = Object.entries(usage.byPurpose ?? {})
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

function UsageBreakdown({
  usage,
  missing = 0,
  estimateLabel = false,
}: {
  usage?: UsageTotals
  missing?: number
  estimateLabel?: boolean
}) {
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
      [
        'Total tokens',
        formatUsageCount(usage.inputTokens + usage.outputTokens, usage.usageIncomplete),
      ],
      ['Input tokens', formatUsageCount(usage.inputTokens, usage.usageIncomplete)],
      ...(historyTokensEstimate == null
        ? []
        : [['History tokens (estimated)', historyTokensEstimate] as const]),
      ['Output tokens', formatUsageCount(usage.outputTokens, usage.usageIncomplete)],
      ['Cache read tokens', formatUsageCount(usage.cacheReadTokens, usage.usageIncomplete)],
      ['Cache write tokens', formatUsageCount(usage.cacheWriteTokens, usage.usageIncomplete)],
      ['Reasoning tokens', formatUsageCount(usage.reasoningTokens, usage.usageIncomplete)],
      ['Model requests', formatUsageCount(usage.requests, usage.usageIncomplete)],
      ...purposeRows(usage),
      ['Successful tool calls', formatUsageCount(usage.toolCalls, usage.usageIncomplete)],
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
      {usage && (usage.costIncomplete || usage.costUsd == null) && (
        <p>Pricing is incomplete. Shown costs include only measured or estimated amounts.</p>
      )}
      {usage?.usageIncomplete && (
        <p>Some usage is unavailable. Token and request counts include only known values.</p>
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
