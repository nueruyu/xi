import { messageBodySelection } from './message-body-selection'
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
  const ids = messageBodySelection(visible, deferred, nearby, requested)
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
