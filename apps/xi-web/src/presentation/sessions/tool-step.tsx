import { elapsedLabel, failurePreview, millisecondsPerSecond } from './format'
import { ChevronRight, Terminal } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useSessionEvent } from '@/application/queries'
import { formatToolDetail, processResult, toolActivity } from './tool-activity'
import { CopyButton, RetryNotice } from 'coding-agent-ui'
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

function Output({ label, text }: { label: string; text: string }) {
  return (
    <div className="tool-output copy-group">
      <div className="output-heading">
        <span>{label}</span>
        <CopyButton label={'Copy ' + label} text={text} />
      </div>
      <pre tabIndex={0}>{text}</pre>
    </div>
  )
}

function ResultOutput({
  result,
  output,
}: {
  result: HistoryRecord
  output: ReturnType<typeof processResult>
}) {
  if (!output)
    return (
      result.detail && (
        <Output label={result.kind === 'tool_error' ? 'Error' : 'Result'} text={result.detail} />
      )
    )
  return (
    <>
      {output.stdout && <Output label="stdout" text={output.stdout} />}
      {output.stderr && <Output label="stderr" text={output.stderr} />}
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
  if (input)
    return (
      query.data.detail && <Output label="Arguments" text={formatToolDetail(query.data.detail)} />
    )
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
  return (
    <div className="tool-activity">
      <details className="tool-step" {...foldout}>
        <summary>
          <ChevronRight size={14} className="tool-chevron" />
          <Terminal size={14} />
          <span className="tool-name">{call.text}</span>
          {typeof description === 'string' && <span className="tool-subject">{description}</span>}
          <span className="tool-state" data-failed={failed || undefined}>
            {state}
          </span>
          <Elapsed start={started?.observedAt} end={result?.observedAt} running={running} />
        </summary>
        {open && (
          <div className="tool-details">
            {command && repository && <code className="tool-repository">{repository}</code>}
            {call.detailDeferred ? (
              <DeferredToolDetail sessionId={sessionId} eventId={call.id} input />
            ) : (
              call.detail && (
                <Output
                  label={command ? 'Command' : 'Arguments'}
                  text={command ?? formatToolDetail(call.detail)}
                />
              )
            )}
            {latestStdout && <Output label="Latest stdout" text={latestStdout} />}
            {latestStderr && <Output label="Latest stderr" text={latestStderr} />}
            {progressText && <Output label="Progress" text={progressText} />}
            {result &&
              (result.detailDeferred ? (
                <DeferredToolDetail sessionId={sessionId} eventId={result.id} />
              ) : (
                <ResultOutput result={result} output={processOutput} />
              ))}
          </div>
        )}
      </details>
      {!open && failure && (
        <p className="tool-failure run-error" role="status">
          {failurePreview(failure)}
        </p>
      )}
    </div>
  )
}
