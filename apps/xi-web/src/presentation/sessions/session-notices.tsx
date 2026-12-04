import type {
  useConversationBodies,
  useLiveHistory,
  useSessionConversation,
} from '@/application/history'
import type { useRunControls } from '@/application/run'
import { Notice, RetryNotice } from 'coding-agent-ui'

export function SessionNotices({
  history,
  bodies,
  query,
  controls,
}: {
  history: ReturnType<typeof useSessionConversation>
  bodies: ReturnType<typeof useConversationBodies>
  query: ReturnType<typeof useLiveHistory>
  controls: ReturnType<typeof useRunControls>
}) {
  return (
    <div className="session-notices">
      {history.historyFailure && (
        <RetryNotice
          className="session-notice"
          message={history.historyFailure.message}
          label="Retry history"
          retry={history.historyFailure.retry}
        />
      )}
      {bodies.error && (
        <RetryNotice
          className="session-notice"
          message={bodies.error}
          label="Retry messages"
          retry={() => void bodies.retry()}
        />
      )}
      {query.connection === 'disconnected' && (
        <Notice>Live updates disconnected. Checking for updates…</Notice>
      )}
      {query.error && (
        <RetryNotice
          className="session-notice"
          message="Could not refresh the session. Showing the last known state."
          label="Retry refresh"
          size="xs"
          disabled={query.isFetching}
          retry={() => void query.refetch()}
        />
      )}
      {controls.error && <Notice tone="error">{controls.error}</Notice>}
    </div>
  )
}
