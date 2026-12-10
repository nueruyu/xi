import type { SessionHistoryApi } from '@xi/api-client'
import { toHistoryRecord } from '@/application/api-mapping'
import type { SessionConnection } from '@/application/read-models'
import type { HistoryRecord } from '@/domain/history'
import type { GenerationPreview } from '@/domain/run'

const closedStreamRetryMs = 3000
const terminalEvents = new Set(['completed', 'failed', 'stopped', 'interrupted', 'cancelled'])

interface SessionHistoryHandlers {
  onEvent: (event: HistoryRecord) => void
  hasOutput?: (runId: string, outputId: string) => boolean
  onConnection?: (status: SessionConnection) => void
  onPreview?: (preview: GenerationPreview | null) => void
  onWorkspaceOpening?: (runId: string | null) => void
}

export function subscribeToSessionHistory(
  api: SessionHistoryApi,
  id: string,
  after: number,
  { onEvent, hasOutput, onConnection, onPreview, onWorkspaceOpening }: SessionHistoryHandlers,
): () => void {
  let disconnect: () => void
  let retry: number | undefined
  let cursor = after
  let currentPreview: GenerationPreview | null = null
  // Undefined means no replacement has arrived; null means the stream cleared.
  let nextPreview: GenerationPreview | null | undefined

  function publishPreview(preview: GenerationPreview | null) {
    currentPreview = preview
    onPreview?.(preview)
  }

  function resetPreview() {
    nextPreview = undefined
    publishPreview(null)
  }

  function isCommitted(preview: GenerationPreview | null) {
    return Boolean(preview?.outputId && hasOutput?.(preview.runId, preview.outputId))
  }

  function receivePreview(preview: GenerationPreview | null) {
    if (isCommitted(preview)) return
    const waitingForText =
      currentPreview?.outputId &&
      currentPreview.outputId !== preview?.outputId &&
      !isCommitted(currentPreview)
    const waitingForReasoning =
      !preview && currentPreview?.kind === 'reasoning' && currentPreview.text.trim()
    if (nextPreview !== undefined || waitingForText || waitingForReasoning) {
      nextPreview = preview
    } else {
      publishPreview(preview)
    }
  }

  function finishPreview() {
    const pending = nextPreview ?? null
    nextPreview = undefined
    publishPreview(isCommitted(pending) ? null : pending)
  }

  function receiveEvent(event: HistoryRecord) {
    onEvent(event)
    if (currentPreview?.runId !== event.runId) return
    if (terminalEvents.has(event.kind)) {
      resetPreview()
      return
    }
    if (currentPreview.kind === 'text' && currentPreview.outputId) {
      if (event.kind !== 'text' || event.outputId !== currentPreview.outputId) return
      finishPreview()
      return
    }
    if (currentPreview.kind !== 'reasoning' || event.kind !== 'reasoning') return
    // A live snapshot may contain only a prefix or a truncated tail of the part.
    const partial = currentPreview.text.trim()
    const matches = partial.startsWith('…')
      ? event.text.includes(partial.slice(1))
      : event.text.trimStart().startsWith(partial)
    if (nextPreview !== undefined || matches) finishPreview()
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
              outputId: preview.output_id ?? undefined,
              text: preview.text,
              toolName: preview.tool_name ?? null,
              kind: preview.kind ?? (preview.tool_name ? 'tool' : 'text'),
            },
          ),
        onWorkspaceOpening,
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
  hasOutput(runId: string, outputId: string): boolean
  receive(event: HistoryRecord): boolean
  refresh(): Promise<void>
}

export function startSessionHistorySync(
  api: SessionHistoryApi,
  id: string,
  cache: LiveHistoryCache,
  handlers: Omit<SessionHistoryHandlers, 'onEvent' | 'hasOutput'>,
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
    hasOutput: (runId, outputId) => cache.hasOutput(runId, outputId),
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
