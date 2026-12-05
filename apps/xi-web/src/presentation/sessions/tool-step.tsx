import { elapsedLabel, failurePreview, millisecondsPerSecond } from './format'
import { Terminal } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useSessionEvent } from '@/application/queries'
import { formatToolDetail, processResult, toolActivity } from './tool-activity'
import { RetryNotice, OutputBlock, Disclosure, DisclosureBody } from 'coding-agent-ui'
import type { RunStatus } from '@/domain/run'
import type { HistoryRecord, RunHistoryRecord } from '@/domain/history'
import { useHistoryFoldout } from './history-foldouts'

function Elapsed({
  start,
  end,
  running,
}: {
  start?: string | null
  end?: string | null
  running: boolean
}) {
  const [now, setNow] = useState(Date.now)
  useEffect(() => {
    if (!running || !start) return
    const timer = window.setInterval(() => setNow(Date.now()), millisecondsPerSecond)
    return () => window.clearInterval(timer)
  }, [running, start])
  if (!start || (!running && !end)) return null
  const label = elapsedLabel(start, end ? Date.parse(end) : now)
  return label && <span className="tool-time">{label}</span>
}

function ResultOutput({
  result,
  output,
}: {
  result: HistoryRecord
  output: ReturnType<typeof processResult>
}) {
  if (!output) {
    const label = result.kind === 'tool_error' ? 'Error' : 'Result'
    return result.detail && <OutputBlock label={label} text={result.detail} />
  }
  return (
    <>
      {output.stdout && <OutputBlock label="stdout" text={output.stdout} />}
      {output.stderr && <OutputBlock label="stderr" text={output.stderr} />}
      {!output.stdout && !output.stderr && <span className="quiet">No output.</span>}
    </>
  )
}

export function DeferredToolDetail({
  sessionId,
  eventId,
  input = false,
}: {
  sessionId: string
  eventId: number
  input?: boolean
}) {
  const query = useSessionEvent(sessionId, eventId)
  if (query.isError)
    return (
      <RetryNotice
        message={query.error.message}
        label={input ? 'Retry arguments' : 'Retry output'}
        retry={() => void query.refetch()}
      />
    )
  if (!query.data) return <p role="status">Loading {input ? 'arguments' : 'output'}…</p>
  if (input) {
    const detail = query.data.detail
    return detail && <OutputBlock label="Arguments" text={formatToolDetail(detail)} />
  }
  return <ResultOutput result={query.data} output={processResult(query.data)} />
}

export function ToolStep({
  sessionId,
  call,
  runStatus,
}: {
  sessionId: string
  call: RunHistoryRecord
  runStatus: RunStatus
}) {
  const { result, started } = call
  const foldout = useHistoryFoldout(`event-${call.id}`)
  const { open } = foldout
  const {
    command,
    description,
    processOutput,
    running,
    failed,
    state,
    failure,
    repository,
    latestStdout,
    latestStderr,
    progressText,
  } = useMemo(() => toolActivity(call, runStatus), [call, runStatus])
  const subject = typeof description === 'string' ? description : null
  return (
    <div className="tool-activity">
      <Disclosure
        className="tool-step"
        variant="activity"
        {...foldout}
        summary={
          <>
            <Terminal size={14} />
            <span className="tool-name">{call.text}</span>
            {subject !== null && <span className="tool-subject">{subject}</span>}
            <span className="tool-state" data-failed={failed || undefined}>
              {state}
            </span>
            <Elapsed start={started?.observedAt} end={result?.observedAt} running={running} />
          </>
        }
      >
        {open && (
          <DisclosureBody>
            {command && repository && <code className="tool-repository">{repository}</code>}
            {call.detailDeferred ? (
              <DeferredToolDetail sessionId={sessionId} eventId={call.id} input />
            ) : (
              call.detail && (
                <OutputBlock
                  label={command ? 'Command' : 'Arguments'}
                  text={command ?? formatToolDetail(call.detail)}
                />
              )
            )}
            {latestStdout && <OutputBlock label="Latest stdout" text={latestStdout} />}
            {latestStderr && <OutputBlock label="Latest stderr" text={latestStderr} />}
            {progressText && <OutputBlock label="Progress" text={progressText} />}
            {result &&
              (result.detailDeferred ? (
                <DeferredToolDetail sessionId={sessionId} eventId={result.id} />
              ) : (
                <ResultOutput result={result} output={processOutput} />
              ))}
          </DisclosureBody>
        )}
      </Disclosure>
      {!open && failure && (
        <p className="tool-failure run-error" role="status">
          {failurePreview(failure)}
        </p>
      )}
    </div>
  )
}
