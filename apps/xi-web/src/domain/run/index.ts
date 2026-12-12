import { exceedsCodePoints } from '@/lib/text-length'
import type { AgentMetrics, UsageBreakdown } from './usage'
export type { AgentMetrics, SessionUsage, ModelUsage, UsageBreakdown } from './usage'

export type RunStatus =
  | 'queued'
  | 'running'
  | 'stopping'
  | 'stopped'
  | 'cancelled'
  | 'completed'
  | 'failed'
  | 'interrupted'

export const modelProfiles = ['low', 'medium', 'high'] as const
export type ModelProfile = (typeof modelProfiles)[number]
export const defaultModelProfile: ModelProfile = 'medium'

export function isModelProfile(value: unknown): value is ModelProfile {
  return modelProfiles.some((profile) => profile === value)
}

export interface GenerationPreview {
  readonly runId: string
  readonly outputId?: string
  readonly text: string
  readonly toolName: string | null
  readonly kind: 'text' | 'reasoning' | 'tool'
}

export interface InstructionText {
  readonly prompt: string
  readonly promptRef?: string
  readonly searchCharacters?: string | null
}

export interface FollowUp extends InstructionText {
  readonly id: string
  readonly delivered: boolean
}

export interface Run extends InstructionText {
  readonly usage?: UsageBreakdown
  readonly metrics?: AgentMetrics
  readonly id: string
  readonly status: RunStatus
  readonly modelProfile: ModelProfile
  readonly createdAt: string
  readonly followUps: readonly FollowUp[]
}

function isInProgress(run: Run) {
  return run.status === 'running' || run.status === 'stopping'
}

export const Run = {
  isInProgress,
  isActive: (run: Run) => run.status === 'queued' || isInProgress(run),
}

export function runQueue(runs: readonly Run[]) {
  const current = runs.find(isInProgress)
  const queuedCount = runs.filter((run) => run.status === 'queued').length
  return { current, queuedCount, active: Boolean(current) || queuedCount > 0 }
}

export const instructionLimit = 100_000

export function instructionExceedsLimit(text: string) {
  return exceedsCodePoints(text, instructionLimit)
}

export function instructionText(value: string) {
  const prompt = value.trim()
  if (!prompt) throw new Error('Enter an instruction.')
  return prompt
}
