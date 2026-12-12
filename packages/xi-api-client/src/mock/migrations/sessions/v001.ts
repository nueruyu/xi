import { addProperty, atProperty, defineMigration, eachItem, transform } from 'json-migration'
import { parse } from 'smol-toml'
import { z } from 'zod'
import {
  eventV0,
  followUpV0,
  profileV0,
  runV0,
  snapshotV0,
  schema as previousSchema,
} from './v000.js'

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

export const schema = z.array(snapshotV1)

type EventV1 = z.infer<typeof eventV1>

const firstActivityId = 1

// Preserve the historical grouping rules for this revision.
const boundaries = new Set([
  'text',
  'completed',
  'follow_up_delivered',
  'approval_requested',
  'commit',
  'pushed',
  'pull_request',
  'stopping',
  'stopped',
  'cancelled',
  'failed',
  'interrupted',
])

const updates = new Set([
  'tool_started',
  'tool_progress',
  'tool_result',
  'tool_error',
  'tool_cancelled',
  'tool_interrupted',
])

function activityId(event: EventV1, previous: readonly EventV1[]) {
  if (event.kind !== 'reasoning' && !event.kind.startsWith('tool_')) return undefined
  const run = previous.filter((item) => item.runId === event.runId)
  if (updates.has(event.kind) && event.toolCallId) {
    const newestFirst = [...run].reverse()
    const call = newestFirst.find(
      (item) =>
        item.kind === 'tool_call' &&
        item.toolCallId === event.toolCallId &&
        item.text === event.text,
    )
    if (call?.activityId !== undefined) return call.activityId
  }

  const lastBoundary = [...run].reverse().find((item) => boundaries.has(item.kind))
  const latestId = run.reduce(
    (id, item) => Math.max(id, item.activityId ?? firstActivityId),
    firstActivityId,
  )
  const first = run.find((item) => item.activityId === latestId)
  if (!first) return firstActivityId
  return lastBoundary && lastBoundary.id > first.id ? latestId + 1 : latestId
}

const maxHttpsHosts = 64
const maxHostnameLength = 253
// Each DNS label is at most 63 ASCII characters and cannot start or end with a hyphen.
const dnsLabel = /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/

function isExactHostname(host: string) {
  const parts = host.split('.')
  return (
    host.length <= maxHostnameLength &&
    parts.length >= 2 &&
    !/^\d+$/.test(parts.at(-1)!) &&
    parts.every((part) => dnsLabel.test(part))
  )
}

function normalizeHttpsHosts(input: readonly string[]) {
  const hosts = [...new Set(input.map((host) => host.trim().toLowerCase()))]
  if (hosts.length > maxHttpsHosts || !hosts.every(isExactHostname))
    throw new Error('Enter exact HTTPS hostnames such as pypi.org, without URLs or wildcards.')
  return hosts
}

function table(value: unknown, keys: string[], path: string): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value) || value instanceof Date)
    throw new Error(path + ': expected a TOML table.')
  for (const key of Object.keys(value))
    if (!keys.includes(key)) throw new Error('Unknown policy key: ' + path + '.' + key)
  return value as Record<string, unknown>
}

function hostList(value: unknown): string[] {
  if (!Array.isArray(value) || !value.every((item): item is string => typeof item === 'string'))
    throw new Error('Expected an array of exact HTTPS hostnames.')
  return normalizeHttpsHosts(value)
}

function parsePolicyDocument(text: string) {
  return table(parse(text), ['repositories', 'network', 'web_research'], 'policy')
}

function inheritedHosts(text: string) {
  const root = parsePolicyDocument(text)
  const network = table(root.network ?? {}, ['allowed_https_hosts'], 'network')
  const hosts = table(
    network.allowed_https_hosts ?? {},
    ['inherit', 'add', 'remove'],
    'network.allowed_https_hosts',
  )
  if (hosts.inherit !== undefined && typeof hosts.inherit !== 'boolean')
    throw new Error('Expected inherit to be a boolean.')
  const add = hostList(hosts.add ?? [])
  const remove = new Set(hostList(hosts.remove ?? []))
  if (add.some((host) => remove.has(host)))
    throw new Error('A host cannot appear in both add and remove.')
  return add
}

function restoreMetadata(detail: z.infer<typeof snapshotV0>) {
  const events: EventV1[] = []
  for (const event of detail.events) {
    const current = { ...event, activityId: event.activityId ?? undefined }
    events.push({ ...current, activityId: current.activityId ?? activityId(current, events) })
  }
  const environment = detail.policy?.environment ?? ''
  return {
    ...detail,
    events,
    policy: {
      environment,
      session: detail.policy?.session ?? '',
      inheritedHosts: detail.policy?.inheritedHosts ?? inheritedHosts(environment),
    },
    updatedAt:
      detail.updatedAt ??
      detail.events.at(-1)?.observedAt ??
      detail.runs.at(-1)?.createdAt ??
      detail.session.createdAt,
  }
}

export const migration = defineMigration(1, previousSchema, schema, [
  eachItem(
    transform(snapshotV0, restoreMetadata),
    atProperty(
      'runs',
      eachItem(addProperty('followUps', []), addProperty('model_profile', 'medium')),
    ),
  ),
])
