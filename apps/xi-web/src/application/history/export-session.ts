import type { SessionHistoryGateway } from '@/application/ports'
import { sessionExportData } from './session-export-data'
import { renderSessionMarkdown } from './session-export-markdown'

export interface SessionExportFile {
  readonly filename: string
  readonly markdown: string
}

export async function exportSession(
  history: Pick<SessionHistoryGateway, 'readFullSessionHistory'>,
  sessionId: string,
): Promise<SessionExportFile> {
  const snapshot = await history.readFullSessionHistory(sessionId)
  return {
    filename: `xi-session-${snapshot.session.id}.md`,
    markdown: renderSessionMarkdown(sessionExportData(snapshot)),
  }
}
