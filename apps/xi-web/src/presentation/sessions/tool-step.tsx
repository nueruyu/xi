import { ChevronRight, Terminal } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useSessionEvent } from '@/application/session'
import { Button } from '@/presentation/ui/button'
import { CopyButton } from '@/presentation/ui/copy-button'
import type { Activity, RunStatus } from '@/domain/run'

function fields(detail: string | null): Record<string, unknown> | null {
  if (!detail) return null
  try {
    let value: unknown = JSON.parse(detail)
    // Older calls persisted the provider's serialized arguments as a JSON string.
    if (typeof value === 'string') value = JSON.parse(value)
    return value && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, unknown> : null
  } catch { return null }
}

export function formatToolDetail(detail: string): string {
  const data = fields(detail)
  return data ? JSON.stringify(data, null, 2) : detail
}

function Elapsed({ start, end, running }: { start?: string | null; end?: string | null; running: boolean }) {
  const [now, setNow] = useState(Date.now)
  useEffect(() => {
    if (!running || !start) return
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [running, start])
  if (!start || (!running && !end)) return null
  const elapsed = Math.max(0, Math.floor(((end ? Date.parse(end) : now) - Date.parse(start)) / 1000))
  if (!Number.isFinite(elapsed)) return null
  return <span className="tool-time">{elapsed < 60 ? elapsed + 's' : Math.floor(elapsed / 60) + 'm ' + elapsed % 60 + 's'}</span>
}

function Output({ label, text }: { label: string; text: string }) {
  return <div className="tool-output copy-group"><div className="output-heading"><span>{label}</span><CopyButton label={'Copy ' + label} text={text} /></div><pre tabIndex={0}>{text}</pre></div>
}

function processResult(result?: Activity) {
  if (result?.kind !== 'tool_result') return null
  const data = fields(result.detail)
  if (typeof data?.exit_code !== 'number') return null
  if (result.detailDeferred) return { code: data.exit_code }
  return typeof data.stdout === 'string' && typeof data.stderr === 'string'
    ? { code: data.exit_code, stdout: data.stdout, stderr: data.stderr } : null
}

function ResultOutput({ result, output }: { result: Activity; output: ReturnType<typeof processResult> }) {
  if (!output) return result.detail && <Output label={result.kind === 'tool_error' ? 'Error' : 'Result'} text={result.detail} />
  return <>
    {output.stdout && <Output label="stdout" text={output.stdout} />}
    {output.stderr && <Output label="stderr" text={output.stderr} />}
    {!output.stdout && !output.stderr && <span className="quiet">No output.</span>}
  </>
}

export function DeferredToolDetail({ sessionId, eventId, input = false }: { sessionId: string; eventId: number; input?: boolean }) {
  const query = useSessionEvent(sessionId, eventId)
  if (query.isError) return <div><p role="alert">{query.error.message}</p>
    <Button type="button" size="sm" variant="outline" onClick={() => void query.refetch()}>Retry {input ? 'arguments' : 'output'}</Button></div>
  if (!query.data) return <p role="status">Loading {input ? 'arguments' : 'output'}…</p>
  if (input) return query.data.detail && <Output label="Arguments" text={formatToolDetail(query.data.detail)} />
  return <ResultOutput result={query.data} output={processResult(query.data)} />
}

export function ToolStep({ sessionId, call, result, progress, runStatus }: { sessionId: string; call: Activity; result?: Activity; progress?: Activity; runStatus: RunStatus }) {
  const [open, setOpen] = useState(false)
  const args = useMemo(() => fields(call.detail), [call.detail])
  const command = typeof args?.command === 'string' ? args.command : null
  const description = command ?? args?.query ?? args?.path ?? args?.repository
  const processOutput = useMemo(() => processResult(result), [result])
  const preview = useMemo(() => progress && result?.kind !== 'tool_result' ? fields(progress.detail) : null, [progress, result])
  const running = !result && (runStatus === 'running' || runStatus === 'stopping')
  const failed = result?.kind === 'tool_error' || (processOutput !== null && processOutput.code !== 0)
  let state = 'No result'
  if (processOutput) state = 'Exit ' + processOutput.code
  else if (failed) state = 'Failed'
  else if (result) state = 'Done'
  else if (runStatus === 'running') state = 'Running'
  else if (runStatus === 'stopping') state = 'Stopping'
  else if (runStatus === 'stopped') state = 'Stopped'
  else if (runStatus === 'interrupted') state = 'Interrupted'
  const failure = result?.kind === 'tool_error' ? result.detail?.split('\n', 1)[0] : null
  return <div className="tool-activity"><details className="tool-step" onToggle={event => setOpen(event.currentTarget.open)}>
    <summary>
      <ChevronRight size={14} className="tool-chevron" /><Terminal size={14} />
      <span className="tool-name">{call.text}</span>
      {typeof description === 'string' && <span className="tool-subject">{description}</span>}
      <span className="tool-state" data-failed={failed || undefined}>{state}</span>
      <Elapsed start={call.observedAt} end={result?.observedAt} running={running} />
    </summary>
    {open && <div className="tool-details">
      {command && typeof args?.repository === 'string' && <code className="tool-repository">{args.repository}</code>}
      {call.detailDeferred ? <DeferredToolDetail sessionId={sessionId} eventId={call.id} input /> : call.detail && <Output label={command ? 'Command' : 'Arguments'} text={command ?? formatToolDetail(call.detail)} />}
      {typeof preview?.stdout === 'string' && preview.stdout && <Output label="Latest stdout" text={preview.stdout} />}
      {typeof preview?.stderr === 'string' && preview.stderr && <Output label="Latest stderr" text={preview.stderr} />}
      {progress?.detail && !result && typeof preview?.stdout !== 'string' && typeof preview?.stderr !== 'string' && <Output label="Progress" text={formatToolDetail(progress.detail)} />}
      {result && (result.detailDeferred
        ? <DeferredToolDetail sessionId={sessionId} eventId={result.id} />
        : <ResultOutput result={result} output={processOutput} />)}
    </div>}
  </details>
    {!open && failure && <p className="tool-failure run-error" role="status">{failure.length > 240 ? failure.slice(0, 240) + '…' : failure}</p>}
  </div>
}
