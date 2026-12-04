import type { GenerationPreview } from '@/domain/run'
import { CodeXml } from 'lucide-react'
import type { useConversationBodies, useSessionConversation } from '@/application/history'
import type { useRunControls } from '@/application/run'
import { Button } from 'coding-agent-ui'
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
  review,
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
  review: (runId: string) => void
}) {
  return (
    <div
      role="region"
      aria-label="Conversation"
      tabIndex={0}
      className="feed"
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
          ref={viewport.earlierButton}
          type="button"
          variant="ghost"
          size="sm"
          className="load-history"
          aria-disabled={history.loadingHistory}
          onClick={() => viewport.showEarlier(true)}
        >
          {history.loadingHistory
            ? 'Loading history…'
            : history.paged
              ? 'Show earlier runs'
              : `Show ${history.earlierCount} earlier runs`}
        </Button>
      )}
      {history.runCount === 0 && (
        <div className="empty-run">
          <CodeXml size={24} />
          <h2>What do you want to build?</h2>
          <p className="quiet">
            The first instruction opens the VM and prepares every repository in this environment.
          </p>
        </div>
      )}
      <HistoryFoldouts>
        {history.runCount > 0 && (
          <div ref={viewport.list} className="history-list" style={{ height: viewport.listHeight }}>
            {viewport.virtualRows.map((item) => {
              const run = history.runsInRange[item.index]
              const toolHistory = history.toolHistoryByRun.get(run.id)
              const changes = history.changes.runs.get(run.id)
              return (
                <div
                  className="history-run"
                  key={run.id}
                  data-index={item.index}
                  ref={viewport.measureRun}
                  style={{ transform: `translateY(${item.start - viewport.scrollMargin}px)` }}
                >
                  <RunHistoryView
                    sessionId={sessionId}
                    run={run}
                    waitingForResponse={waitingRun === run.id}
                    preview={run.status === 'running' && preview?.runId === run.id ? preview : null}
                    openingWorkspace={run.status === 'running' && openingRun === run.id}
                    number={history.rangeStartIndex + item.index + 1}
                    records={history.historyByRun.get(run.id) ?? []}
                    bodies={bodies}
                    tools={
                      toolHistory && {
                        summary: toolHistory,
                        expanded: history.expandedToolGroupsByRunId.has(run.id),
                        change: (steps) => history.changeExpandedTools(run.id, steps),
                      }
                    }
                    actions={{
                      deleting,
                      focusComposer,
                      review: changes && {
                        open: () => review(run.id),
                        repositories: [...changes.keys()],
                      },
                      cancel: run.status === 'queued' ? () => controls.cancel(run.id) : undefined,
                      cancelling: controls.cancellingId === run.id,
                    }}
                  />
                </div>
              )
            })}
          </div>
        )}
      </HistoryFoldouts>
      {history.laterCount > 0 && (
        <Button
          type="button"
          size="sm"
          variant="ghost"
          className="load-history"
          aria-disabled={history.loadingHistory}
          onClick={history.showLater}
        >
          {history.paged ? 'Show later runs' : `Show ${history.laterCount} later runs`}
        </Button>
      )}
    </div>
  )
}
