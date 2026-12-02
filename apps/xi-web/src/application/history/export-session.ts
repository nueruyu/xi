import type { FullSessionHistory } from '@/application/read-models'
import { sessionExportData } from './session-export-data'
import { renderSessionMarkdown } from './session-export-markdown'

export interface SessionExportFile {
  readonly filename: string
  readonly markdown: string
}

export function exportSession(snapshot: FullSessionHistory): SessionExportFile {
  return {
    filename: `xi-session-${snapshot.session.id}.md`,
    markdown: renderSessionMarkdown(sessionExportData(snapshot)),
  }
}
