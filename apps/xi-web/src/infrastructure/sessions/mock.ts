import type { EnvironmentGateway } from '@/application/environment'
import type { SessionConnection, SessionDetail, WorkbenchGateway } from '@/application/workbench'
import {
  type MessageRef,
  Run,
  type Activity,
  type ApprovalDecision,
  type PublicationProposal,
  type PublicationScope,
} from '@/domain/run'
import type { Session, SessionListItem } from '@/domain/session'

import { parsePolicy } from '@/infrastructure/environments'
import { MockRepositoryAccess, type MockRepositoryContext } from './mock-repository-access'

const storageKey = 'xi.mock.sessions'
type Listener = (event: Activity) => void
type StoredSessionDetail = SessionDetail & MockRepositoryContext

export class MockSessionGateway implements WorkbenchGateway {
  private details = new Map<string, StoredSessionDetail>()
  private access = new MockRepositoryAccess()
  private afterPush = new Map<string, PublicationProposal>()
  private submissions = new Map<
    string,
    { kind: 'queue' | 'follow-up'; runId: string; prompt: string }
  >()
  private listeners = new Map<string, Set<Listener>>()

  constructor(private environments: EnvironmentGateway) {
    const saved = localStorage.getItem(storageKey)
    if (saved) {
      for (const detail of JSON.parse(saved) as StoredSessionDetail[]) {
        const runs = detail.runs.map((run): Run =>
          run.status === 'running' || run.status === 'stopping'
            ? { ...run, followUps: run.followUps ?? [], status: 'interrupted' }
            : { ...run, followUps: run.followUps ?? [] },
        )
        this.details.set(detail.session.id, { ...detail, runs })
      }
      this.save()
      for (const id of this.details.keys()) this.startNext(id)
    }
  }

  private save() {
    localStorage.setItem(storageKey, JSON.stringify([...this.details.values()]))
  }

  private detail(id: string) {
    const detail = this.details.get(id)
    if (!detail) throw new Error('Session not found.')
    return detail
  }

  private event(
    id: string,
    runId: string,
    kind: string,
    text: string,
    repository: string | null = null,
    detail: string | null = null,
    toolCallId?: string,
  ) {
    const state = this.detail(id)
    const event = {
      id: (state.events.at(-1)?.id ?? 0) + 1,
      runId,
      kind,
      text,
      detail,
      repository,
      toolCallId,
      observedAt: new Date().toISOString(),
    }
    this.details.set(id, { ...state, events: [...state.events, event] })
    this.save()
    for (const listener of this.listeners.get(id) ?? []) listener(event)
  }

  async listSessions(): Promise<readonly SessionListItem[]> {
    return [...this.details.values()]
      .map((detail): SessionListItem => {
        const active = detail.runs.find(
          (run) => run.status === 'running' || run.status === 'stopping',
        )
        const queuedRuns = detail.runs.filter((run) => run.status === 'queued').length
        return {
          ...detail.session,
          queuedRuns,
          lastEventId: detail.events.at(-1)?.id ?? 0,
          workState:
            active?.status === 'stopping'
              ? 'stopping'
              : active
                ? this.access.pending(detail.session.id)
                  ? 'approval'
                  : 'running'
                : queuedRuns
                  ? 'queued'
                  : null,
        }
      })
      .reverse()
  }

  async getSession(id: string): Promise<SessionDetail> {
    const { session, runs, events } = this.detail(id)
    return { session, runs, events }
  }

  async getActivityPage(id: string, after: number) {
    return this.detail(id)
      .events.filter((event) => event.id > after)
      .slice(0, 100)
  }

  async getToolPage(id: string, runId: string, after: number, through: number) {
    return this.detail(id)
      .events.filter(
        (event) =>
          event.runId === runId &&
          event.kind.startsWith('tool_') &&
          event.kind !== 'tool_history' &&
          event.id > after &&
          event.id <= through,
      )
      .slice(0, 100)
  }

  async getMessageCharacters(_id: string, ids: readonly MessageRef[]) {
    return new Map(ids.map((id) => [id, null]))
  }

  async getMessageBodies(id: string, ids: readonly MessageRef[]) {
    const detail = this.detail(id)
    const values = new Map<MessageRef, string>()
    for (const event of detail.events) if (ids.includes(event.id)) values.set(event.id, event.text)
    for (const run of detail.runs) {
      for (const input of [run, ...run.followUps]) {
        if (input.promptRef && ids.includes(input.promptRef))
          values.set(input.promptRef, input.prompt)
      }
    }
    return values
  }

  async getEvent(id: string, eventId: number) {
    const event = this.detail(id).events.find((item) => item.id === eventId)
    if (!event) throw new Error('Event not found.')
    return event
  }

  async getPatch(id: string, eventId: number) {
    const event = this.detail(id).events.find(
      (item) =>
        item.id === eventId &&
        (item.kind === 'diff' || item.kind === 'run_diff') &&
        item.detail === null,
    )
    if (!event) throw new Error('Patch not found.')
    return event.text
  }

  async getSessionRuns(id: string) {
    return { runs: this.detail(id).runs, partial: false }
  }

  async createSession(environmentId: string, title: string): Promise<Session> {
    const env = (await this.environments.listEnvironments()).find(
      (item) => item.id === environmentId,
    )
    if (!env) throw new Error('Environment not found.')
    const session = {
      id: crypto.randomUUID(),
      environmentId,
      environmentName: env.name,
      repositories: env.repositories,
      title: title.trim() || 'New session',
      createdAt: new Date().toISOString(),
      deleting: false,
    }
    this.details.set(session.id, {
      session,
      policy: { environment: env.repositoryPolicy ?? '', session: '' },
      runs: [],
      events: [],
    })
    this.save()
    return session
  }

  async getRepositoryPolicy(id: string) {
    const detail = this.detail(id)
    return detail.policy ?? { environment: '', session: '' }
  }

  async saveRepositoryPolicy(id: string, text: string) {
    const detail = this.detail(id)
    parsePolicy(text, detail.session.repositories)
    const policy = { environment: detail.policy?.environment ?? '', session: text }
    this.details.set(id, { ...detail, policy })
    this.save()
    return policy
  }

  async renameSession(id: string, title: string): Promise<Session> {
    const detail = this.detail(id)
    if (detail.session.deleting) throw new Error('The session is deleting.')
    title = title.trim()
    if (!title || Array.from(title).length > 200)
      throw new Error('Enter a session title of 1 to 200 characters.')
    const session = { ...detail.session, title }
    this.details.set(id, { ...detail, session })
    this.save()
    return session
  }

  async deleteSession(id: string) {
    if (this.detail(id).runs.some(Run.isActive))
      throw new Error('Wait for the active run to finish before deleting.')
    this.details.delete(id)
    this.access.clear(id)
    for (const key of this.submissions.keys())
      if (key.startsWith(`${id}:`)) this.submissions.delete(key)
    this.save()
  }

  async sendMessage(id: string, prompt: string, submissionId?: string): Promise<Run> {
    const model = this.detail(id)
    const key = submissionId ? `${id}:${submissionId}` : undefined
    const prior = key ? this.submissions.get(key) : undefined
    if (prior) {
      const existing = model.runs.find((run) => run.id === prior.runId)
      if (!existing || prior.kind !== 'queue' || prior.prompt !== prompt) {
        throw new Error('This submission was already used for a different instruction.')
      }
      return existing
    }
    const run: Run = {
      id: crypto.randomUUID(),
      prompt,
      status: 'queued',
      createdAt: new Date().toISOString(),
      followUps: [],
    }
    this.details.set(id, { ...model, runs: [...model.runs, run] })
    if (key) this.submissions.set(key, { kind: 'queue', runId: run.id, prompt })
    this.event(id, run.id, 'queued', 'Instruction queued.')
    this.startNext(id)
    return run
  }

  async sendFollowUp(
    id: string,
    runId: string,
    prompt: string,
    submissionId?: string,
  ): Promise<void> {
    const key = submissionId ? `${id}:${submissionId}` : undefined
    const prior = key ? this.submissions.get(key) : undefined
    if (prior) {
      if (prior.kind !== 'follow-up' || prior.runId !== runId || prior.prompt !== prompt) {
        throw new Error('This submission was already used for a different instruction.')
      }
      return
    }
    const run = this.detail(id).runs.find((item) => item.id === runId)
    if (!run) throw new Error('Run not found in this session.')
    if (run.status !== 'running') throw new Error('This run no longer accepts live instructions.')
    if (!prompt.trim()) throw new Error('Enter a follow-up instruction.')
    const instruction = { id: crypto.randomUUID(), prompt: prompt.trim(), delivered: false }
    this.updateRun(id, runId, (current) => ({
      ...current,
      followUps: [...current.followUps, instruction],
    }))
    if (key) this.submissions.set(key, { kind: 'follow-up', runId, prompt })
    this.event(id, runId, 'follow_up_accepted', '', null, instruction.id)
  }

  async cancelQueuedRun(id: string, runId: string): Promise<void> {
    const run = this.detail(id).runs.find((item) => item.id === runId)
    if (!run) throw new Error('Run not found in this session.')
    if (run.status === 'cancelled') return
    if (run.status !== 'queued')
      throw new Error('Only queued runs can be cancelled. Use Stop run for work in progress.')
    this.updateRun(id, runId, (item) => ({ ...item, status: 'cancelled' }))
    this.event(id, runId, 'cancelled', 'Cancelled before execution.')
  }

  async stopRun(id: string, runId: string): Promise<void> {
    const model = this.detail(id)
    const run = model.runs.find((item) => item.id === runId)
    if (!run) throw new Error('Run not found in this session.')
    if (run.status === 'stopping' || run.status === 'stopped') return
    if (run.status !== 'running') throw new Error('This run is not running.')
    this.access.cancelPending(id)
    this.afterPush.delete(runId)
    this.event(id, runId, 'stopping', 'Stop requested.')
    this.details.set(id, {
      ...this.detail(id),
      runs: model.runs.map((item) => (item.id === runId ? { ...item, status: 'stopped' } : item)),
    })
    this.event(id, runId, 'stopped', 'Run stopped. Workspace changes were kept.')
    this.startNext(id)
  }

  private startNext(id: string) {
    const state = this.detail(id)
    if (state.runs.some((run) => run.status === 'running' || run.status === 'stopping')) return
    const run = state.runs.find((item) => item.status === 'queued')
    if (!run) return

    const repository = state.session.repositories[0] ?? null
    this.details.set(id, {
      ...state,
      runs: state.runs.map((item) => (item.id === run.id ? { ...item, status: 'running' } : item)),
    })
    this.event(id, run.id, 'started', 'Run started.')
    const shellCallId = crypto.randomUUID()
    this.event(
      id,
      run.id,
      'tool_call',
      'shell',
      repository,
      JSON.stringify({ command: 'git status --short', repository }),
      shellCallId,
    )
    window.setTimeout(() => {
      const current = this.details.get(id)
      if (!current?.runs.some((item) => item.id === run.id && item.status === 'running')) return
      const running = current.runs.find((item) => item.id === run.id)!
      for (const instruction of running.followUps.filter((item) => !item.delivered)) {
        this.updateRun(id, run.id, (item) => ({
          ...item,
          followUps: item.followUps.map((entry) =>
            entry.id === instruction.id ? { ...entry, delivered: true } : entry,
          ),
        }))
        this.event(id, run.id, 'follow_up_delivered', '', null, instruction.id)
      }
      this.event(
        id,
        run.id,
        'tool_result',
        'shell',
        repository,
        JSON.stringify({ exit_code: 0, stdout: '', stderr: '' }),
        shellCallId,
      )
      const previouslyRecorded = current.events.some(
        (event) => event.kind === 'diff' && event.repository === repository,
      )
      this.event(
        id,
        run.id,
        'diff',
        'diff --git a/README.md b/README.md\n--- a/README.md\n+++ b/README.md\n@@ -0,0 +1 @@\n+ Sample workspace change\n',
        repository,
      )
      this.event(id, run.id, 'run_diff', '', repository, previouslyRecorded ? null : 'workspace')
      // Simulate an agent proposing an action. This never grants permission.
      const action = /\bpull request\b|\bopen a pr\b/i.test(run.prompt)
        ? 'pull_request'
        : /\bpush\b/i.test(run.prompt)
          ? 'push'
          : null
      if (action && repository) {
        const proposal: PublicationProposal = {
          id: crypto.randomUUID(),
          runId: run.id,
          action,
          repository,
          branch: `xi/session-${id}`,
          commit: 'd84f64880a7bb65ff26894c419a652fa40ad829b',
          baseBranch: action === 'pull_request' ? 'main' : null,
          title: action === 'pull_request' ? 'Example PR (simulated)' : null,
          body:
            action === 'pull_request'
              ? 'Shows the publication flow without writing to GitHub.'
              : null,
        }
        if (
          action === 'pull_request' &&
          !current.events.some(
            (event) =>
              event.kind === 'pushed' &&
              event.repository === repository &&
              event.text === proposal.commit,
          )
        ) {
          this.afterPush.set(run.id, proposal)
          this.propose(id, {
            ...proposal,
            id: crypto.randomUUID(),
            action: 'push',
            title: null,
            body: null,
            baseBranch: null,
          })
        } else this.propose(id, proposal)
        return
      }
      this.complete(id, run.id)
    }, 550)
  }

  private updateRun(id: string, runId: string, update: (run: Run) => Run) {
    const detail = this.detail(id)
    this.details.set(id, {
      ...detail,
      runs: detail.runs.map((run) => (run.id === runId ? update(run) : run)),
    })
    this.save()
  }

  private complete(id: string, runId: string) {
    this.updateRun(id, runId, (run) => ({ ...run, status: 'completed' }))
    this.event(id, runId, 'completed', 'Mock run completed. No real VM or GitHub request was used.')
    this.startNext(id)
  }

  private finishProposal(id: string, proposal: PublicationProposal, allowed: boolean) {
    const next = this.afterPush.get(proposal.runId)
    this.afterPush.delete(proposal.runId)
    if (allowed) {
      this.publish(id, proposal)
      if (next) {
        this.propose(id, next)
        return
      }
    } else this.event(id, proposal.runId, 'text', 'Operation denied.')
    this.complete(id, proposal.runId)
  }

  private publish(id: string, proposal: PublicationProposal) {
    const { runId, repository, commit, action, title } = proposal
    if (action === 'push') this.event(id, runId, 'pushed', commit, repository)
    if (action === 'pull_request') {
      this.event(
        id,
        runId,
        'pull_request',
        `https://github.com/${repository}/pull/1`,
        repository,
        title,
      )
    }
  }

  async getPublicationApprovals(id: string) {
    this.detail(id)
    return this.access.approvals(id)
  }

  async getPublicationDiff(id: string, approvalId: string) {
    const proposal = this.access.pending(id)
    if (proposal?.id !== approvalId)
      throw new Error('This publication request is no longer pending.')
    return {
      baseCommit: 'a'.repeat(40),
      commit: proposal.commit,
      patch:
        'diff --git a/example.py b/example.py\n--- a/example.py\n+++ b/example.py\n@@ -1 +1 @@\n-old_value = 1\n+new_value = 2\n',
    }
  }

  async decidePublication(id: string, approvalId: string, decision: ApprovalDecision) {
    const { proposal, allowed } = this.access.decide(id, approvalId, decision, this.detail(id))
    this.finishProposal(id, proposal, allowed)
  }

  async revokePublication(id: string, scope: PublicationScope) {
    this.access.revoke(id, scope)
  }

  private propose(id: string, proposal: PublicationProposal) {
    const allowed = this.access.propose(id, proposal, this.detail(id))
    if (allowed !== undefined) this.finishProposal(id, proposal, allowed)
  }

  subscribe(
    id: string,
    after: number,
    listener: Listener,
    onConnection?: (status: SessionConnection) => void,
  ) {
    const listeners = this.listeners.get(id) ?? new Set<Listener>()
    this.listeners.set(id, listeners)
    listeners.add(listener)
    onConnection?.('live')
    for (const event of this.detail(id).events) if (event.id > after) listener(event)
    return () => {
      listeners.delete(listener)
    }
  }
}
