import type { RunStatus } from '@/domain/run'
import {
  toolOutcome,
  displayedToolState,
  type HistoryRecord,
  type ToolOutcome,
  type DisplayedToolState,
  type RunHistoryRecord,
} from '@/domain/history'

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

export function processResult(result?: HistoryRecord) {
  if (!result || toolOutcome(result) !== 'completed') return null
  const data = fields(result.detail)
  if (typeof data?.exit_code !== 'number') return null
  if (result.detailDeferred) return { code: data.exit_code }
  return typeof data.stdout === 'string' && typeof data.stderr === 'string'
    ? { code: data.exit_code, stdout: data.stdout, stderr: data.stderr }
    : null
}

export const terminalToolLabels: Record<ToolOutcome, string> = {
  completed: 'Done',
  failed: 'Failed',
  cancelled: 'Cancelled',
  interrupted: 'Interrupted',
}

const toolLabels: Record<DisplayedToolState, string> = {
  ...terminalToolLabels,
  waiting: 'Waiting',
  running: 'Running',
  stopping: 'Stopping',
  unknown: 'No result',
}

export function toolActivity(call: RunHistoryRecord, runStatus: RunStatus) {
  const { result, progress } = call
  const state = displayedToolState(call, runStatus)
  const args = fields(call.detail)
  const command = typeof args?.command === 'string' ? args.command : null
  const description = command ?? args?.query ?? args?.path ?? args?.repository
  const processOutput = processResult(result)
  const preview = progress && !result ? fields(progress.detail) : null
  const running = state === 'running' || state === 'stopping'
  const failed = state === 'failed' || (processOutput !== null && processOutput.code !== 0)
  const failure =
    state === 'failed'
      ? result?.detail?.split('\n', 1)[0]
      : failed
        ? (processOutput?.stderr || processOutput?.stdout)?.trimEnd().split('\n').at(-1)
        : null
  return {
    command,
    description,
    processOutput,
    running,
    failed,
    state: processOutput ? 'Exit ' + processOutput.code : toolLabels[state],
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
