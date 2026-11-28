import { useLoadRunTools } from '@/application/session'
import type { Activity } from '@/domain/run'
import { Button } from '@/presentation/ui'

export function ToolHistoryButton({
  sessionId,
  marker,
  expanded,
  change,
}: {
  sessionId: string
  marker: Activity
  expanded: boolean
  change: (events?: readonly Activity[]) => void
}) {
  const load = useLoadRunTools(sessionId, marker)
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
          else if (!load.isPending) load.mutate(undefined, { onSuccess: change })
        }}
      >
        {expanded
          ? 'Hide tool activity'
          : load.isPending
            ? 'Loading tool activity…'
            : 'Show tool activity (' + marker.text + ')'}
      </Button>
      {load.error && <small role="alert">{load.error.message}</small>}
    </>
  )
}
