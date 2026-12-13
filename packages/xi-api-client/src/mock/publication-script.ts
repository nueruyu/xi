import type { StoredSnapshot, StoredPublication, StoredRun } from './models.js'

type ScriptedProposal = Omit<StoredPublication, 'id'>
const sampleCommit = 'd84f64880a7bb65ff26894c419a652fa40ad829b'
const push = { action: 'push', title: null, body: null, baseBranch: null } as const
const pullRequest = {
  action: 'pull_request',
  title: 'Example PR (simulated)',
  body: 'Shows the publication flow without writing to GitHub.',
  baseBranch: 'main',
} as const
const requests = [
  { pattern: /\bpull request\b|\bopen a pr\b/i, operation: pullRequest },
  { pattern: /\bpush\b/i, operation: push },
]

export function publicationScript(
  { session, remoteHeads }: StoredSnapshot,
  run: StoredRun,
): ScriptedProposal[] {
  const repository = session.repositories[0]
  const operation = requests.find((request) => request.pattern.test(run.prompt))?.operation
  if (!repository || !operation) return []
  const scope = {
    runId: run.id,
    repository,
    branch: `xi/session-${session.id}`,
    commit: sampleCommit,
  }
  const requested = { ...scope, ...operation }
  if (operation.action === 'push' || remoteHeads[repository] === scope.commit) return [requested]
  return [{ ...scope, ...push }, requested]
}
