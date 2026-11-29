import type { RunStatus } from '@/domain/run'
import { toolOutcome, type Activity, type ToolOutcome } from '@/domain/history'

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
  if (typeof data?.exit_code !== 'number') return null
  if (result.detailDeferred) return { code: data.exit_code }
  return typeof data.stdout === 'string' && typeof data.stderr === 'string'
    ? { code: data.exit_code, stdout: data.stdout, stderr: data.stderr }
    : null
}

const unfinishedToolLabels: Partial<Record<RunStatus, string>> = {
  running: 'Running',
  stopping: 'Stopping',
  stopped: 'Stopped',
  interrupted: 'Interrupted',
}

export const terminalToolLabels: Record<ToolOutcome, string> = {
  completed: 'Done',
  failed: 'Failed',
  cancelled: 'Cancelled',
  interrupted: 'Interrupted',
}

function toolState(
  status: RunStatus,
  result: Activity | undefined,
  output: ReturnType<typeof processResult>,
) {
  if (output) return 'Exit ' + output.code
  const outcome = result && toolOutcome(result.kind)
  if (outcome) return terminalToolLabels[outcome]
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
  const preview = progress && !result ? fields(progress.detail) : null
  const running = !result && (runStatus === 'running' || runStatus === 'stopping')
  const failed =
    result?.kind === 'tool_error' || (processOutput !== null && processOutput.code !== 0)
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
