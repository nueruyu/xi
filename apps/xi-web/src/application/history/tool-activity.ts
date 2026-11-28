import type { Activity, RunStatus } from '@/domain/run'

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
    result?.kind === 'tool_error' || (processOutput !== null && processOutput.code !== 0)
  let state = 'No result'
  if (processOutput) state = 'Exit ' + processOutput.code
  else if (failed) state = 'Failed'
  else if (result) state = 'Done'
  else if (runStatus === 'running') state = 'Running'
  else if (runStatus === 'stopping') state = 'Stopping'
  else if (runStatus === 'stopped') state = 'Stopped'
  else if (runStatus === 'interrupted') state = 'Interrupted'
  const failure = result?.kind === 'tool_error' ? result.detail?.split('\n', 1)[0] : null
  return {
    command,
    description,
    processOutput,
    running,
    failed,
    state,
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
