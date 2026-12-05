import { failurePreview } from './format'
import { useMemo } from 'react'
import { useSessionEvent } from '@/application/queries'
import { formatToolDetail, processResult, toolActivity } from './tool-activity'
import { RetryNotice, OutputBlock, ToolActivity, Text, Notice } from 'coding-agent-ui'
import type { RunStatus } from '@/domain/run'
import type { HistoryRecord, RunHistoryRecord } from '@/domain/history'
import { useHistoryFoldout } from './history-foldouts'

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
      {!output.stdout && !output.stderr && <Text tone="muted">No output.</Text>}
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
  if (!query.data) return <Notice>Loading {input ? 'arguments' : 'output'}…</Notice>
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
    <ToolActivity
      {...foldout}
      title={call.text}
      subject={subject}
      state={state}
      failed={failed}
      start={started?.observedAt}
      end={result?.observedAt}
      running={running}
      repository={command ? repository : undefined}
      failure={failure ? failurePreview(failure) : undefined}
    >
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
    </ToolActivity>
  )
}
