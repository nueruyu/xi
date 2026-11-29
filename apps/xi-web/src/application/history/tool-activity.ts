import type { RunStatus } from '@/domain/run'
import type { Activity } from '@/domain/history'

function fields(detail: string | null): Record<string, unknown> | null {
  if (!detail) return null
  try {
    let value: unknown = JSON.parse(detail)
    // Older calls persisted the provider's serialized arguments as a JSON string.
    if (typeof value === 'string') value = JSON.parse(value)
    return value && typeof value === 'object' && !Array.isArray(value)
      ? (value as Record<string, unknown>)
      : null
  } catch {
    return null
  }
}

export function formatToolDetail(detail: string): string {
  const data = fields(detail)
  return data ? JSON.stringify(data, null, 2) : detail
}

export function processResult(result?: Activity) {
  if (result?.kind !== 'tool_result') return null
  const data = fields(result.detail)
  if (!data) return null
  const code = typeof data.exit_code === 'number' ? data.exit_code : undefined
  const sessionId = typeof data.session_id === 'string' ? data.session_id : undefined
  if (code === undefined && !sessionId) return null
  if (result.detailDeferred) return { code, sessionId }
  return typeof data.stdout === 'string' && typeof data.stderr === 'string'
    ? { code, sessionId, stdout: data.stdout, stderr: data.stderr }
    : null
}

const unfinishedToolLabels: Partial<Record<RunStatus, string>> = {
  running: 'Running',
  stopping: 'Stopping',
  stopped: 'Stopped',
  interrupted: 'Interrupted',
}

function toolState(
  status: RunStatus,
  result: Activity | undefined,
  output: ReturnType<typeof processResult>,
) {
  if (output?.sessionId) return 'Continued in background'
  if (output?.code !== undefined) return 'Exit ' + output.code
  if (result) return result.kind === 'tool_error' ? 'Failed' : 'Done'
  return unfinishedToolLabels[status] ?? 'No result'
}

export function toolActivity(
  call: Activity,
  runStatus: RunStatus,
  result?: Activity,
  progress?: Activity,
) {
  const args = fields(call.detail)
  const command = typeof args?.command === 'string' ? args.command : null
  const description = command ?? args?.query ?? args?.path ?? args?.repository
  const processOutput = processResult(result)
  const preview = progress && result?.kind !== 'tool_result' ? fields(progress.detail) : null
  const running = !result && (runStatus === 'running' || runStatus === 'stopping')
  const failed =
    result?.kind === 'tool_error' || (processOutput?.code !== undefined && processOutput.code !== 0)
  const failure = result?.kind === 'tool_error' ? result.detail?.split('\n', 1)[0] : null
  return {
    command,
    description,
    processOutput,
    running,
    failed,
    state: toolState(runStatus, result, processOutput),
    failure,
    repository: typeof args?.repository === 'string' ? args.repository : undefined,
    latestStdout: typeof preview?.stdout === 'string' ? preview.stdout : undefined,
    latestStderr: typeof preview?.stderr === 'string' ? preview.stderr : undefined,
    progressText:
      progress?.detail &&
      !result &&
      typeof preview?.stdout !== 'string' &&
      typeof preview?.stderr !== 'string'
        ? formatToolDetail(progress.detail)
        : undefined,
  }
}
