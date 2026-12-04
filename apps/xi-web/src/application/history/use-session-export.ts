import { useSessionExportQuery } from '@/application/queries'
import { exportSession } from './export-session'

export function useSessionExport(id: string) {
  return useSessionExportQuery(id, exportSession)
}
