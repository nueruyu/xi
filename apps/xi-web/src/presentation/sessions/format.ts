import type { ModelProfile } from '@/domain/run'

export const profileLabels: Record<ModelProfile, string> = {
  low: 'Low',
  medium: 'Medium',
  high: 'High',
}

const shortCommitLength = 12
const failurePreviewLength = 240
const secondsPerMinute = 60
export const millisecondsPerSecond = 1000

export function shortCommit(commit: string) {
  return commit.slice(0, shortCommitLength)
}

export function failurePreview(failure: string) {
  return failure.length > failurePreviewLength
    ? failure.slice(0, failurePreviewLength) + '…'
    : failure
}

export function elapsedLabel(start: string, endMs: number) {
  const seconds = Math.max(0, Math.floor((endMs - Date.parse(start)) / millisecondsPerSecond))
  if (!Number.isFinite(seconds)) return null
  return seconds < secondsPerMinute
    ? seconds + 's'
    : Math.floor(seconds / secondsPerMinute) + 'm ' + (seconds % secondsPerMinute) + 's'
}
