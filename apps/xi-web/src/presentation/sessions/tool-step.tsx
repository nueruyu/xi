import { ChevronRight, Terminal } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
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

export function ToolStep({ call, result, progress, runStatus }: { call: Activity; result?: Activity; progress?: Activity; runStatus: RunStatus }) {
  const [open, setOpen] = useState(false)
  const args = useMemo(() => fields(call.detail), [call.detail])
  const shell = call.text === 'shell'
  const command = shell && typeof args?.command === 'string' ? args.command : null
  const description = command ?? args?.query ?? args?.path ?? args?.repository
  const data = useMemo(() => shell && result?.kind === 'tool_result' ? fields(result.detail) : null, [shell, result])
  const preview = useMemo(() => progress && result?.kind !== 'tool_result' ? fields(progress.detail) : null, [progress, result])
  const shellOutput = data && typeof data.exit_code === 'number' && typeof data.stdout === 'string' && typeof data.stderr === 'string'
    ? { code: data.exit_code, stdout: data.stdout, stderr: data.stderr } : null
  const running = !result && (runStatus === 'running' || runStatus === 'stopping')
  const failed = result?.kind === 'tool_error' || (shellOutput !== null && shellOutput.code !== 0)
  let state = 'No result'
  if (shellOutput) state = 'Exit ' + shellOutput.code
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
      {call.detail && <Output label={command ? 'Command' : 'Arguments'} text={command ?? formatToolDetail(call.detail)} />}
      {typeof preview?.stdout === 'string' && preview.stdout && <Output label="Latest stdout" text={preview.stdout} />}
      {typeof preview?.stderr === 'string' && preview.stderr && <Output label="Latest stderr" text={preview.stderr} />}
      {shellOutput && <>
        {shellOutput.stdout && <Output label="stdout" text={shellOutput.stdout} />}
        {shellOutput.stderr && <Output label="stderr" text={shellOutput.stderr} />}
        {!shellOutput.stdout && !shellOutput.stderr && <span className="quiet">No output.</span>}
      </>}
      {!shellOutput && result?.detail && <Output label={failed ? 'Error' : 'Result'} text={result.detail} />}
    </div>}
  </details>
    {!open && failure && <p className="tool-failure run-error" role="status">{failure.length > 240 ? failure.slice(0, 240) + '…' : failure}</p>}
  </div>
}
