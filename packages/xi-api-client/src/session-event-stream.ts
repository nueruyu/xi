import type { components } from './schema.js'

export interface SessionEventHandlers {
  onActivity: (event: components['schemas']['SessionTimelineEntryDTO']) => void
  onGenerationPreview?: (preview: components['schemas']['GenerationPreview'] | null) => void
  onWorkspaceOpening?: (runId: string | null) => void
  onSummaryUpdated?: (runId: string | null) => void
  onReplayEnd?: (through: number) => void
  onOpen?: () => void
  onError?: (closed: boolean) => void
}

export function openSessionEventStream(url: string, handlers: SessionEventHandlers): () => void {
  const source = new EventSource(url)
  source.onopen = () => handlers.onOpen?.()
  source.onerror = () => handlers.onError?.(source.readyState === EventSource.CLOSED)
  source.addEventListener('activity', (event: MessageEvent<string>) => {
    handlers.onActivity(JSON.parse(event.data))
  })
  source.addEventListener('generation_preview', (event: MessageEvent<string>) => {
    handlers.onGenerationPreview?.(JSON.parse(event.data))
  })
  source.addEventListener('workspace_opening', (event: MessageEvent<string>) => {
    handlers.onWorkspaceOpening?.(JSON.parse(event.data))
  })
  source.addEventListener('summary_updated', (event: MessageEvent<string>) => {
    handlers.onSummaryUpdated?.(JSON.parse(event.data))
  })
  source.addEventListener('replay_end', (event: MessageEvent<string>) => {
    handlers.onReplayEnd?.(Number(event.data))
  })
  return () => source.close()
}
