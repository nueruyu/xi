import type { SessionHistoryApi } from '@xi/api-client'
import { toHistoryRecord } from '@/application/api-mapping'
import type { SessionConnection } from '@/application/read-models'
import type { HistoryRecord } from '@/domain/history'
import type { GenerationPreview } from '@/domain/run'

const closedStreamRetryMs = 3000
const terminalEvents = new Set(['completed', 'failed', 'stopped', 'interrupted', 'cancelled'])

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
  let currentPreview: GenerationPreview | null = null
  let awaitingReasoning = false
  let nextPreview: GenerationPreview | null = null

  function publishPreview(preview: GenerationPreview | null) {
    currentPreview = preview
    onPreview?.(preview)
  }

  function resetPreview() {
    awaitingReasoning = false
    nextPreview = null
    publishPreview(null)
  }

  function receivePreview(preview: GenerationPreview | null) {
    if (awaitingReasoning) {
      nextPreview = preview
    } else if (!preview && currentPreview?.kind === 'reasoning' && currentPreview.text.trim()) {
      // The preview clear can precede the durable reasoning event on SSE.
      awaitingReasoning = true
    } else {
      publishPreview(preview)
    }
  }

  function receiveEvent(event: HistoryRecord) {
    onEvent(event)
    if (currentPreview?.runId !== event.runId) return
    if (terminalEvents.has(event.kind)) {
      resetPreview()
      return
    }
    if (currentPreview.kind !== 'reasoning' || event.kind !== 'reasoning') return
    // A live snapshot may contain only a prefix or a truncated tail of the part.
    const partial = currentPreview.text.trim()
    const matches = partial.startsWith('…')
      ? event.text.includes(partial.slice(1))
      : event.text.trimStart().startsWith(partial)
    if (awaitingReasoning || matches) {
      const pending = nextPreview
      awaitingReasoning = false
      nextPreview = null
      publishPreview(pending)
    }
  }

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
          resetPreview()
          onWorkspaceOpening?.(null)
          onConnection?.('disconnected')
          // Browsers retry dropped streams, but close permanently on some HTTP errors.
          if (closed) retry = window.setTimeout(connect, closedStreamRetryMs)
        },
        onGenerationPreview: (preview) =>
          receivePreview(
            preview && {
              runId: preview.run_id,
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
          receiveEvent(entry)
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
  receive(event: HistoryRecord): boolean
  refresh(): Promise<void>
}

export function startSessionHistorySync(
  api: SessionHistoryApi,
  id: string,
  cache: LiveHistoryCache,
  handlers: Omit<SessionHistoryHandlers, 'onEvent'>,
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
  }
}
