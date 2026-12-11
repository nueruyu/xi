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
  onSummaryUpdated?: (runId: string | null) => void
}

export function subscribeToSessionHistory(
  api: SessionHistoryApi,
  id: string,
  after: number,
  {
    onEvent,
    onConnection,
    onPreview,
    onWorkspaceOpening,
    onSummaryUpdated,
  }: SessionHistoryHandlers,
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
              outputId: preview.output_id ?? undefined,
              text: preview.text,
              toolName: preview.tool_name ?? null,
              kind: preview.kind ?? (preview.tool_name ? 'tool' : 'text'),
            },
          ),
        onWorkspaceOpening,
        onSummaryUpdated,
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

interface LiveHistoryCache {
  resumeCursor(): number
  setPreview(preview: GenerationPreview | null): void
  receive(event: HistoryRecord): boolean
  refresh(): Promise<void>
}

export function startSessionHistorySync(
  api: SessionHistoryApi,
  id: string,
  cache: LiveHistoryCache,
  handlers: Omit<SessionHistoryHandlers, 'onEvent' | 'onPreview'>,
) {
  let alive = true
  let syncing = false
  let dirty = false
  async function sync() {
    syncing = true
    while (dirty && alive) {
      dirty = false
      await cache.refresh()
    }
    syncing = false
  }
  const unsubscribe = subscribeToSessionHistory(api, id, cache.resumeCursor(), {
    ...handlers,
    onPreview: (preview) => cache.setPreview(preview),
    onEvent: (event) => {
      if (cache.receive(event)) {
        dirty = true
        if (!syncing) void sync()
      }
    },
  })
  return () => {
    alive = false
    unsubscribe()
    cache.setPreview(null)
  }
}
