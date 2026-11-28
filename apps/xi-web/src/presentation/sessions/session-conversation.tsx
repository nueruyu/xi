import { CodeXml } from 'lucide-react'
import type { useConversationBodies, useSessionConversation } from '@/application/history'
import type { useRunControls } from '@/application/session'
import { Button, TabsContent } from 'coding-agent-ui'
import { RunTranscript } from './run-transcript'
import type { useConversationViewport } from './use-conversation-viewport'

export function SessionConversation({
  sessionId,
  history,
  viewport,
  bodies,
  controls,
  draft,
  review,
}: {
  sessionId: string
  history: ReturnType<typeof useSessionConversation>
  viewport: ReturnType<typeof useConversationViewport>
  bodies: ReturnType<typeof useConversationBodies>
  controls: ReturnType<typeof useRunControls>
  draft: { reuse: (prompt: string) => void; canReuse: boolean; hasDraft: boolean }
  review: (runId: string) => void
}) {
  return (
    <TabsContent
      value="conversation"
      className="feed"
      keepMounted
      ref={viewport.panel}
      onScroll={viewport.onScroll}
    >
      {history.earlierCount > 0 && (
        <Button
          ref={viewport.earlierButton}
          type="button"
          variant="ghost"
          size="sm"
          className="load-history"
          onClick={() => viewport.showEarlier(true)}
        >
          Show {history.earlierCount} earlier runs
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
      {history.visibleRuns.map((run, offset) => {
        const marker = history.markers.get(run.id)
        return (
          <RunTranscript
            key={run.id}
            sessionId={sessionId}
            run={run}
            number={history.firstVisible + offset + 1}
            entries={history.byRun.get(run.id) ?? []}
            bodies={bodies}
            tools={
              marker && {
                marker,
                expanded: history.openedTools.has(marker.id),
                change: (steps) => history.changeExpandedTools(marker.id, steps),
              }
            }
            actions={{
              ...draft,
              review: history.changes.runs.has(run.id) ? () => review(run.id) : undefined,
              cancel: run.status === 'queued' ? () => controls.cancel(run.id) : undefined,
              cancelling: controls.cancellingId === run.id,
            }}
          />
        )
      })}
      {history.laterCount > 0 && (
        <Button
          type="button"
          size="sm"
          variant="ghost"
          className="load-history"
          onClick={history.showLater}
        >
          Show {history.laterCount} later runs
        </Button>
      )}
    </TabsContent>
  )
}
