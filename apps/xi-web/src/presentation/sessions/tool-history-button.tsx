import { useLoadRunTools } from '@/application/queries'
import type { HistoryRecord, ToolHistorySummary } from '@/domain/history'
import { Button } from 'coding-agent-ui'

export function ToolHistoryButton({
  sessionId,
  summary,
  expanded,
  change,
}: {
  sessionId: string
  summary: ToolHistorySummary
  expanded: boolean
  change: (events?: readonly HistoryRecord[]) => void
}) {
  const load = useLoadRunTools(sessionId, summary)
  return (
    <>
      <Button
        type="button"
        size="xs"
        variant="ghost"
        aria-expanded={expanded}
        aria-disabled={load.isPending}
        onClick={() => {
          if (expanded) change()
          else if (!load.isPending)
            load.mutate(undefined, {
              onSuccess: (records) => {
                change(records)
                load.reset()
              },
            })
        }}
      >
        {expanded
          ? 'Hide tool activity'
          : load.isPending
            ? 'Loading tool activity…'
            : 'Show tool activity (' + summary.eventCount + ')'}
      </Button>
      {load.error && <small role="alert">{load.error.message}</small>}
    </>
  )
}
