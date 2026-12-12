import { failurePreview } from './format'
import { useMemo } from 'react'
import { useHistoryRecord } from '@/application/history'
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
  const { record, error, reload } = useHistoryRecord(sessionId, eventId)
  if (error)
    return (
      <RetryNotice
        message={error}
        label={input ? 'Retry arguments' : 'Retry output'}
        retry={reload}
      />
    )
  if (!record) return <Notice>Loading {input ? 'arguments' : 'output'}…</Notice>
  if (input) {
    const detail = record.detail
    return detail && <OutputBlock label="Arguments" text={formatToolDetail(detail)} />
  }
  return <ResultOutput result={record} output={processResult(record)} />
}

export function ToolStep({
  sessionId,
  call,
  runStatus,
  onInspect,
}: {
  sessionId: string
  call: RunHistoryRecord
  runStatus: RunStatus
  onInspect?: () => void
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
      onInspect={onInspect}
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
