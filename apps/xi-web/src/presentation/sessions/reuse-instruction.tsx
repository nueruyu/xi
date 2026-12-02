import { useInstructionReuse } from '@/application/run'
import { Button } from 'coding-agent-ui'

export function ReuseInstruction({
  sessionId,
  prompt,
  deleting,
  onReuse,
}: {
  sessionId: string
  prompt: string
  deleting: boolean
  onReuse: () => void
}) {
  const { hasDraft, canReuse, reuse } = useInstructionReuse(sessionId, deleting)
  return (
    <Button
      type="button"
      size="xs"
      variant="outline"
      disabled={!canReuse}
      onClick={() => {
        reuse(prompt)
        onReuse()
      }}
    >
      {hasDraft ? 'Append to draft' : 'Use in draft'}
    </Button>
  )
}
