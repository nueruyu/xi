import { Button } from '../../ui/controls/index.js'

export function DeferredMessage({
  label,
  loading = false,
  load,
}: {
  label: string
  loading?: boolean
  load: () => void
}) {
  return (
    <Button
      type="button"
      size="xs"
      variant="ghost"
      aria-busy={loading || undefined}
      onClick={(event) => {
        event.currentTarget.parentElement?.focus({ preventScroll: true })
        load()
      }}
    >
      {loading ? 'Loading message…' : label}
    </Button>
  )
}
