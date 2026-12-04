import { messageBodyBatchSize } from '@/application/read-models'
import type { MessageRef } from '@/domain/history'

export function selectMessageBodyIds(
  visible: boolean,
  deferred: readonly MessageRef[],
  nearby: ReadonlySet<MessageRef>,
  requested: MessageRef | null,
) {
  // Explicit clicks must still load when there are more nearby messages than a page can hold.
  const priority = requested !== null && deferred.includes(requested) ? [requested] : []
  return visible
    ? [...priority, ...deferred.filter((id) => id !== requested && nearby.has(id))].slice(
        0,
        messageBodyBatchSize,
      )
    : []
}
