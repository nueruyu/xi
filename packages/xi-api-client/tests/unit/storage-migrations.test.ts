import { expect, it } from 'vitest'
import { allowedHttpsHosts } from '@xi/shared/network-policy'
import { loadMockStorage } from '../../src/mock/json-storage.js'
import { environmentMigrator } from '../../src/mock/migrations/environments/index.js'
import { sessionMigrator } from '../../src/mock/migrations/sessions/index.js'

it('restores a legacy environment policy and retains its explicit hosts', () => {
  const environment = {
    id: 'e',
    name: 'Environment',
    image: 'python:3.11',
    repositories: ['example/tools'],
    repositoryPolicy: '[repositories."example/tools"]\nread = "deny"',
    httpsHosts: ['mirror.example.org'],
  }
  const { state } = environmentMigrator.migrate({ version: 0, state: [environment] })
  expect(state[0].environmentPolicy).toContain('read = "deny"')
  expect(allowedHttpsHosts(state[0].environmentPolicy)).toEqual(environment.httpsHosts)
  expect(state[0].httpsHosts).toEqual(environment.httpsHosts)
  expect(state[0]).not.toHaveProperty('repositoryPolicy')
})

it('upgrades session metadata without performing runtime recovery', () => {
  const timestamp = '2026-01-01T00:00:00Z'
  const run = { id: 'r', prompt: 'Task', status: 'running', createdAt: timestamp }
  const event = {
    id: 1,
    runId: 'r',
    kind: 'reasoning',
    text: 'Think',
    detail: null,
    repository: null,
  }
  const snapshot = {
    session: {
      id: 's',
      environmentId: 'e',
      environmentName: 'Environment',
      repositories: ['example/tools'],
      title: null,
      createdAt: timestamp,
      deleting: false,
    },
    runs: [run],
    events: [event],
  }
  const pushed = { ...event, id: 2, kind: 'pushed', repository: 'example/tools', text: 'commit' }
  const result = sessionMigrator.migrate({
    version: 0,
    state: [{ ...snapshot, events: [event, pushed] }],
  })
  expect(result.migrated).toBe(true)
  expect(result.state[0]).toMatchObject({
    session: snapshot.session,
    runs: [{ ...run, model_profile: 'medium', followUps: [] }],
    events: [{ ...event, activityId: 1 }, pushed],
    remoteHeads: { 'example/tools': pushed.text },
    updatedAt: timestamp,
    policy: { session: '', environment: '', inheritedHosts: [] },
  })
  expect(sessionMigrator.migrate(sessionMigrator.document(result.state)).migrated).toBe(false)
})

it('rewrites a legacy mock document and never overwrites an unsupported version', () => {
  let saved = JSON.stringify([])
  const storage = {
    getItem: () => saved,
    setItem: (_key: string, value: string) => {
      saved = value
    },
  }
  expect(loadMockStorage(storage, 'environments', environmentMigrator)).toEqual([])
  expect(JSON.parse(saved)).toEqual({ version: environmentMigrator.version, state: [] })
  saved = JSON.stringify({ version: environmentMigrator.version + 1, state: [] })
  const future = saved
  expect(() => loadMockStorage(storage, 'environments', environmentMigrator)).toThrow(
    'Unsupported JSON version',
  )
  expect(saved).toBe(future)
})

it('reconciles both development versions of session storage without losing targets or remote heads', () => {
  const repository = 'example/tools'
  const policy = '[repositories."example/tools"]\npush.session_branch = "allow"'
  const snapshot = {
    session: {
      id: 's',
      environmentId: 'e',
      environmentName: 'Environment',
      repositories: [repository],
      title: null,
      createdAt: '2026-01-01T00:00:00Z',
      deleting: false,
    },
    events: [],
    runs: [],
    policy: { session: policy, environment: '', inheritedHosts: [] },
  }
  const managedTargets = [{ repository, number: 7 }]
  const result = sessionMigrator.migrate({
    version: 2,
    state: [
      { ...snapshot, remoteHeads: { [repository]: 'commit' } },
      { ...snapshot, session: { ...snapshot.session, managedTargets } },
    ],
  })
  expect(result.state[0].remoteHeads).toEqual({ [repository]: 'commit' })
  expect(result.state[1].remoteHeads).toEqual({})
  expect(result.state[1].session.managedTargets).toEqual(managedTargets)
  for (const detail of result.state) {
    expect(detail.policy.session).toContain('managed = "ask"')
    expect(detail.policy.session).not.toContain('session_branch')
  }
})
