import { useSessionEvent, useSessionPatch } from '@/application/queries'

export function useHistoryRecord(sessionId: string, eventId: number) {
  const query = useSessionEvent(sessionId, eventId)
  return {
    record: query.data,
    error: query.error?.message,
    reload: () => void query.refetch(),
  }
}

export function useRepositoryPatch(sessionId: string, eventId: number) {
  const query = useSessionPatch(sessionId, eventId)
  return {
    patch: query.data,
    error: query.error?.message,
    reload: () => void query.refetch(),
  }
}
