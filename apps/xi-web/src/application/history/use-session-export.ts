import { useSessionExportQuery } from '@/application/queries'
import { buildSessionExportData } from './session-export-data'

export function useSessionExport(sessionId: string) {
  const query = useSessionExportQuery(sessionId, buildSessionExportData)
  return {
    snapshot: query.data,
    loading: query.isFetching,
    error: query.error?.message,
    reload: () => void query.refetch(),
  }
}
