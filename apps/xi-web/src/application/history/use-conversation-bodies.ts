import { messageBodyBatchSize } from '@/application/read-models'
import { useState } from 'react'
import type { MessageRef } from '@/domain/history'
import { useMessageBodies } from '@/application/queries'

export function useConversationBodies(
  sessionId: string,
  visible: boolean,
  deferred: readonly MessageRef[],
  nearby: ReadonlySet<MessageRef>,
) {
  const [requested, setRequested] = useState<MessageRef | null>(null)
  // Explicit clicks must still load when there are more nearby messages than a page can hold.
  const priority = requested !== null && deferred.includes(requested) ? [requested] : []
  const ids = visible
    ? [...priority, ...deferred.filter((id) => id !== requested && nearby.has(id))].slice(
        0,
        messageBodyBatchSize,
      )
    : []
  const query = useMessageBodies(sessionId, ids)
  return {
    error: query.error?.message,
    retry: query.refetch,
    isLoading: (id: MessageRef) => query.isFetching && ids.includes(id),
    request: (id: MessageRef) => {
      setRequested(id)
      if (query.isError && ids.includes(id)) void query.refetch()
    },
  }
}
