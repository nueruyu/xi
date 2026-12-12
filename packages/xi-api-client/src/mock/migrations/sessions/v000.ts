import { z } from 'zod'

const sessionV0 = z.object({
  id: z.string(),
  environmentId: z.string(),
  environmentName: z.string(),
  repositories: z.array(z.string()),
  title: z.string().nullable(),
  createdAt: z.string(),
  deleting: z.boolean(),
})
const statusV0 = z.enum([
  'queued',
  'running',
  'stopping',
  'stopped',
  'cancelled',
  'completed',
  'failed',
  'interrupted',
])
export const profileV0 = z.enum(['low', 'medium', 'high'])
export const followUpV0 = z.object({
  id: z.string(),
  prompt: z.string(),
  delivered: z.boolean(),
  promptRef: z.string().optional(),
})
const summaryV0 = z.object({ title: z.string(), content: z.string() })
const usageV0 = z.object({
  requests: z.number(),
  unmeasuredRequests: z.number().optional(),
  toolCalls: z.number(),
  inputTokens: z.number(),
  outputTokens: z.number(),
  cacheReadTokens: z.number(),
  cacheWriteTokens: z.number(),
  reasoningTokens: z.number(),
  costUsd: z.number().nullable(),
  peakContextWindowUsed: z.number().nullish(),
  historyTokensEstimate: z.number().nullish(),
})
export const runV0 = z.object({
  id: z.string(),
  prompt: z.string(),
  status: statusV0,
  model_profile: profileV0.optional(),
  createdAt: z.string(),
  followUps: z.array(followUpV0).optional(),
  summary: summaryV0.optional(),
  promptRef: z.string().optional(),
  usage: usageV0.nullish(),
})
const toolStateV0 = z.enum(['queued', 'running', 'completed', 'failed', 'cancelled', 'interrupted'])
export const eventV0 = z.looseObject({
  id: z.number(),
  runId: z.string(),
  kind: z.string(),
  text: z.string(),
  detail: z.string().nullable(),
  repository: z.string().nullable(),
  activityId: z.number().nullish(),
  textDeferred: z.boolean().optional(),
  detailDeferred: z.boolean().optional(),
  toolCallId: z.string().nullish(),
  toolState: toolStateV0.nullish(),
  observedAt: z.string().nullish(),
})
const policyV0 = z.object({
  session: z.string().optional(),
  environment: z.string().optional(),
  inheritedHosts: z.array(z.string()).optional(),
})
export const snapshotV0 = z.object({
  session: sessionV0,
  runs: z.array(runV0),
  events: z.array(eventV0),
  policy: policyV0.optional(),
  updatedAt: z.string().optional(),
  summary: z.object({ title: z.string().nullable(), content: z.string() }).optional(),
  sessionUsage: z.object({ recorded: usageV0.optional(), missingRuns: z.number() }).nullish(),
})

export const schema = z.array(snapshotV0)
