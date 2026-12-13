import type { GenerationPreview } from '@/domain/run'
import { CodeXml } from 'lucide-react'
import type { useConversationBodies, useSessionConversation } from '@/application/history'
import type { useRunControls } from '@/application/run'
import {
  ConversationViewport,
  Button,
  EmptyState,
  VirtualHistory,
  VirtualHistoryItem,
} from 'coding-agent-ui'
import { RunHistoryView } from './run-history-view'
import { HistoryFoldouts } from './history-foldouts'
import type { useConversationViewport } from './use-conversation-viewport'

export function SessionConversation({
  sessionId,
  history,
  preview,
  openingRun,
  waitingRun,
  viewport,
  bodies,
  controls,
  deleting,
  focusComposer,
  onInspectRun,
  onInspectTool,
  onInspectInference,
}: {
  sessionId: string
  waitingRun?: string
  preview: GenerationPreview | null
  openingRun: string | null
  history: ReturnType<typeof useSessionConversation>
  viewport: ReturnType<typeof useConversationViewport>
  bodies: ReturnType<typeof useConversationBodies>
  controls: ReturnType<typeof useRunControls>
  deleting: boolean
  focusComposer: () => void
  onInspectRun: (runId: string, number: number, tab?: 'changes' | 'usage') => void
  onInspectTool?: (runId: string, number: number, callId: string, executionId: string) => void
  onInspectInference?: (runId: string, number: number, modelRequestId: number) => void
}) {
  return (
    <ConversationViewport
      ref={viewport.panel}
      onScroll={viewport.onScroll}
      onFocusCapture={(event) => {
        const article = event.target.closest<HTMLElement>('article[data-run-id]')
        viewport.setFocusedRun(article?.dataset.runId)
      }}
      onBlurCapture={(event) => {
        if (
          !(event.relatedTarget instanceof HTMLElement) ||
          !event.currentTarget.contains(event.relatedTarget)
        )
          viewport.setFocusedRun(undefined)
      }}
    >
      {history.earlierCount > 0 && (
        <Button
          variant="ghost"
          size="sm"
          ref={viewport.earlierButton}
          aria-disabled={history.loadingHistory}
          onClick={() => viewport.showEarlier(true)}
        >
          {history.loadingHistory ? 'Loading history…' : 'Show earlier runs'}
        </Button>
      )}
      {history.runCount === 0 && (
        <EmptyState icon={<CodeXml size={24} />} title="What do you want to build?">
          The first instruction opens the VM and prepares every repository in this environment.
        </EmptyState>
      )}
      <HistoryFoldouts>
        {history.runCount > 0 && (
          <VirtualHistory ref={viewport.list} height={viewport.listHeight}>
            {viewport.virtualRows.map((item) => {
              const run = history.runsInRange[item.index]
              const changes = history.changes.runs.get(run.id)
              const number = history.rangeStartIndex + item.index + 1
              return (
                <VirtualHistoryItem
                  key={run.id}
                  index={item.index}
                  ref={viewport.measureRun}
                  offset={item.start - viewport.scrollMargin}
                >
                  <RunHistoryView
                    sessionId={sessionId}
                    run={run}
                    waitingForResponse={waitingRun === run.id}
                    preview={run.status === 'running' && preview?.runId === run.id ? preview : null}
                    openingWorkspace={run.status === 'running' && openingRun === run.id}
                    number={number}
                    records={history.historyByRun.get(run.id) ?? []}
                    bodies={bodies}
                    toolSummary={history.toolHistoryByRun.get(run.id)}
                    actions={{
                      deleting,
                      focusComposer,
                      inspect: () => onInspectRun(run.id, number),
                      inspectTool: onInspectTool
                        ? (callId, executionId) =>
                            onInspectTool(run.id, number, callId, executionId)
                        : undefined,
                      inspectInference: onInspectInference
                        ? (modelRequestId) => onInspectInference(run.id, number, modelRequestId)
                        : undefined,
                      usage: () => onInspectRun(run.id, number, 'usage'),
                      changes: changes && {
                        open: () => onInspectRun(run.id, number, 'changes'),
                        repositories: [...changes.keys()],
                      },
                      cancel: run.status === 'queued' ? () => controls.cancel(run.id) : undefined,
                      cancelling: controls.cancellingId === run.id,
                    }}
                  />
                </VirtualHistoryItem>
              )
            })}
          </VirtualHistory>
        )}
      </HistoryFoldouts>
      {history.laterCount > 0 && (
        <Button
          variant="ghost"
          size="sm"
          aria-disabled={history.loadingHistory}
          onClick={history.showLater}
        >
          Show later runs
        </Button>
      )}
    </ConversationViewport>
  )
}
