import { allowedHttpsHosts } from '@xi/shared/network-policy'
import { createJsonMigrator, defineMigration } from 'json-migration'
import { z } from 'zod'
import { activityId } from '../activity-grouping.js'
import type { StoredSessionSnapshot } from '../models.js'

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
const profileV0 = z.enum(['low', 'medium', 'high'])
const followUpV0 = z.object({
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
const runV0 = z.object({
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
const eventV0 = z.looseObject({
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
const snapshotV0 = z.object({
  session: sessionV0,
  runs: z.array(runV0),
  events: z.array(eventV0),
  policy: policyV0.optional(),
  updatedAt: z.string().optional(),
  summary: z.object({ title: z.string().nullable(), content: z.string() }).optional(),
  sessionUsage: z.object({ recorded: usageV0.optional(), missingRuns: z.number() }).nullish(),
})
const runV1 = runV0.extend({
  model_profile: profileV0,
  followUps: z.array(followUpV0),
})
const eventV1 = eventV0.extend({ activityId: z.number().optional() })
const policyV1 = z.object({
  session: z.string(),
  environment: z.string(),
  inheritedHosts: z.array(z.string()),
})
const snapshotV1 = snapshotV0.extend({
  runs: z.array(runV1),
  events: z.array(eventV1),
  policy: policyV1,
})

function upgradeSession(detail: z.infer<typeof snapshotV0>): z.infer<typeof snapshotV1> {
  const runs: z.infer<typeof runV1>[] = detail.runs.map((run) => ({
    ...run,
    followUps: run.followUps ?? [],
    model_profile: run.model_profile ?? 'medium',
  }))
  const events: z.infer<typeof eventV1>[] = []
  for (const event of detail.events) {
    const current = { ...event, activityId: event.activityId ?? undefined }
    events.push({ ...current, activityId: current.activityId ?? activityId(current, events) })
  }
  const environment = detail.policy?.environment ?? ''
  return {
    ...detail,
    runs,
    events,
    policy: {
      environment,
      session: detail.policy?.session ?? '',
      inheritedHosts: detail.policy?.inheritedHosts ?? allowedHttpsHosts(environment, []),
    },
    updatedAt:
      detail.updatedAt ??
      detail.events.at(-1)?.observedAt ??
      runs.at(-1)?.createdAt ??
      detail.session.createdAt,
  }
}

const sessionsV0 = z.array(snapshotV0)
const sessionsV1 = z.array(snapshotV1)
export const sessionMigrator = createJsonMigrator<readonly StoredSessionSnapshot[]>(sessionsV1, [
  defineMigration(sessionsV0, (snapshots) => snapshots.map(upgradeSession)),
])
