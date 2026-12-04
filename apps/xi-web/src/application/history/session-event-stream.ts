import type { SessionHistoryApi } from '@xi/api-client'
import { toHistoryRecord } from '@/application/api-mapping'
import type { SessionConnection } from '@/application/read-models'
import type { HistoryRecord } from '@/domain/history'
import type { GenerationPreview } from '@/domain/run'

const closedStreamRetryMs = 3000

interface SessionHistoryHandlers {
  onEvent: (event: HistoryRecord) => void
  onConnection?: (status: SessionConnection) => void
  onPreview?: (preview: GenerationPreview | null) => void
  onWorkspaceOpening?: (runId: string | null) => void
}

export function subscribeToSessionHistory(
  api: SessionHistoryApi,
  id: string,
  after: number,
  { onEvent, onConnection, onPreview, onWorkspaceOpening }: SessionHistoryHandlers,
): () => void {
  let disconnect: () => void
  let retry: number | undefined
  let cursor = after
  const connect = () => {
    disconnect = api.streamEvents(
      id,
      {
        cursor,
        compact: true,
        defer_patch_inputs: true,
        include_preview: onPreview || onWorkspaceOpening ? true : undefined,
        include_reasoning_preview: onPreview ? true : undefined,
      },
      {
        onOpen: () => onConnection?.('live'),
        onError: (closed) => {
          onPreview?.(null)
          onWorkspaceOpening?.(null)
          onConnection?.('disconnected')
          // Browsers retry dropped streams, but close permanently on some HTTP errors.
          if (closed) retry = window.setTimeout(connect, closedStreamRetryMs)
        },
        onGenerationPreview: (preview) =>
          onPreview?.(
            preview && {
              runId: preview.run_id,
              text: preview.text,
              toolName: preview.tool_name ?? null,
              kind: preview.kind ?? (preview.tool_name ? 'tool' : 'text'),
            },
          ),
        onWorkspaceOpening,
        onActivity: (event) => {
          const entry = toHistoryRecord(event)
          cursor = Math.max(cursor, entry.id)
          onEvent(entry)
        },
      },
    )
  }
  connect()
  return () => {
    window.clearTimeout(retry)
    disconnect()
  }
}
