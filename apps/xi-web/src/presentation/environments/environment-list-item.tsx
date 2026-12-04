import { Boxes, ChevronRight } from 'lucide-react'
import type { Environment } from '@/domain/environment'

export function EnvironmentListItem({
  env,
  hasDraft,
  onOpen,
}: {
  env: Environment
  hasDraft: boolean
  onOpen: (trigger: HTMLButtonElement) => void
}) {
  return (
    <button
      type="button"
      aria-haspopup="dialog"
      onClick={(event) => onOpen(event.currentTarget)}
    >
      <Boxes aria-hidden="true" size={19} />
      <span>
        <strong>{env.name}</strong>
        <small>
          {env.repositories.length}{' '}
          {env.repositories.length === 1 ? 'repository' : 'repositories'}
          {hasDraft && ' · Unsaved edits'}
        </small>
      </span>
      <code>{env.image}</code>
      <ChevronRight aria-hidden="true" size={15} />
    </button>
  )
}
