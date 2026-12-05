import { Boxes } from 'lucide-react'
import { ResourceListItem } from 'coding-agent-ui'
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
    <ResourceListItem
      icon={<Boxes aria-hidden="true" size={19} />}
      title={env.name}
      description={
        <>
          {env.repositories.length} {env.repositories.length === 1 ? 'repository' : 'repositories'}
          {hasDraft && ' · Unsaved edits'}
        </>
      }
      detail={env.image}
      onOpen={onOpen}
    />
  )
}
