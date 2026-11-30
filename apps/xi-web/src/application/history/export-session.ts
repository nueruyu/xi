import type { SessionHistoryGateway } from '@/application/ports'
import { sessionExportData } from './session-export-data'
import { renderSessionMarkdown } from './session-export-markdown'

export interface SessionExportFile {
  readonly filename: string
  readonly markdown: string
}

export async function exportSession(
  history: Pick<SessionHistoryGateway, 'getSnapshot'>,
  sessionId: string,
): Promise<SessionExportFile> {
  const snapshot = await history.getSnapshot(sessionId, 'full')
  return {
    filename: `xi-session-${snapshot.session.id}.md`,
    markdown: renderSessionMarkdown(sessionExportData(snapshot)),
  }
}
