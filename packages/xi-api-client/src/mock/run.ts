import type { ApiSchemas, RunApi } from '../api.js'
import { HttpError } from '../http.js'
import { publicationScript } from './publication-script.js'
import type { MockSessionStore, NewSessionEvent } from './store.js'
import type { MockRepositoryAccess } from './repository-access.js'
import {
  managedTargets,
  runDto,
  runInProgress,
  type StoredPublication,
  type StoredRun,
} from './models.js'

function instructionText(text: string) {
  const prompt = text.trim()
  if (!prompt) throw new HttpError(422, 'Enter an instruction.')
  return prompt
}

const mockSummaryTitleLimit = 80
const simulatedRunDelayMs = 550

export class MockRunApi implements RunApi {
  async listModelProfiles(): Promise<ApiSchemas['CodingModelProfileDTO'][]> {
    return [
      { profile: 'low', model: 'mock:fast', reasoning_effort: null },
      { profile: 'medium', model: 'mock:balanced', reasoning_effort: 'medium' },
      { profile: 'high', model: 'mock:deep', reasoning_effort: 'high' },
    ]
  }

  constructor(
    private store: MockSessionStore,
    private access: MockRepositoryAccess,
  ) {
    for (const { session } of store.all()) this.startNext(session.id)
  }

  private afterPush = new Map<string, StoredPublication>()

  private submissions = new Map<
    string,
    | { kind: 'queue'; runId: string; prompt: string; modelProfile: ApiSchemas['ModelProfile'] }
    | { kind: 'follow-up'; runId: string; prompt: string }
  >()

  async getSessionRun(id: string, runId: string) {
    const run = this.store.get(id).runs.find((run) => run.id === runId)
    if (!run) throw new HttpError(404, 'Run not found in this session.')
    return { ...runDto(run), summary: run.summary }
  }

  async sendMessage(id: string, body: ApiSchemas['SendMessageRequest']) {
    const model = this.store.get(id)
    const modelProfile = body.model_profile ?? 'medium'
    const prompt = instructionText(body.prompt)
    const submissionId = body.submission_id
    const key = submissionId ? `${id}:${submissionId}` : undefined
    const prior = key ? this.submissions.get(key) : undefined
    if (prior) {
      const existing = model.runs.find((run) => run.id === prior.runId)
      if (
        !existing ||
        prior.kind !== 'queue' ||
        prior.prompt !== prompt ||
        prior.modelProfile !== modelProfile
      ) {
        throw new HttpError(409, 'This submission was already used for a different instruction.')
      }
      return { run: runDto(existing) }
    }
    const run: StoredRun = {
      id: crypto.randomUUID(),
      prompt,
      status: 'queued',
      model_profile: modelProfile,
      createdAt: new Date().toISOString(),
      followUps: [],
    }
    if (key) this.submissions.set(key, { kind: 'queue', runId: run.id, prompt, modelProfile })
    this.store.record(id, { runId: run.id, kind: 'queued', text: 'Instruction queued.' }, [
      ...model.runs,
      run,
    ])
    this.startNext(id)
    return { run: runDto(run) }
  }

  async sendFollowUp(
    id: string,
    runId: string,
    body: ApiSchemas['SendFollowUpRequest'],
  ): Promise<void> {
    const prompt = instructionText(body.prompt)
    const submissionId = body.submission_id
    const key = submissionId ? `${id}:${submissionId}` : undefined
    const prior = key ? this.submissions.get(key) : undefined
    if (prior) {
      if (prior.kind !== 'follow-up' || prior.runId !== runId || prior.prompt !== prompt) {
        throw new HttpError(409, 'This submission was already used for a different instruction.')
      }
      return
    }
    const run = this.store.get(id).runs.find((item) => item.id === runId)
    if (!run) throw new HttpError(409, 'Run not found in this session.')
    if (run.status !== 'running')
      throw new HttpError(409, 'This run no longer accepts live instructions.')
    const instruction = { id: crypto.randomUUID(), prompt, delivered: false }
    if (key) this.submissions.set(key, { kind: 'follow-up', runId, prompt })
    this.recordRunChange(
      id,
      { runId, kind: 'follow_up_accepted', text: '', detail: instruction.id },
      (current) => ({
        ...current,
        followUps: [...current.followUps, instruction],
      }),
    )
  }

  async stopRun(id: string, runId: string): Promise<void> {
    const model = this.store.get(id)
    const run = model.runs.find((item) => item.id === runId)
    if (!run) throw new HttpError(409, 'Run not found in this session.')
    if (run.status === 'stopping' || run.status === 'stopped') return
    if (run.status !== 'running') throw new HttpError(409, 'This run is not running.')
    this.access.cancelPending(id)
    this.afterPush.delete(runId)
    this.store.record(id, { runId, kind: 'stopping', text: 'Stop requested.' })
    this.recordRunChange(
      id,
      { runId, kind: 'stopped', text: 'Run stopped. Workspace changes were kept.' },
      (item) => ({ ...item, status: 'stopped' }),
    )
    this.startNext(id)
  }

  async cancelQueuedRun(id: string, runId: string): Promise<void> {
    const run = this.store.get(id).runs.find((item) => item.id === runId)
    if (!run) throw new HttpError(409, 'Run not found in this session.')
    if (run.status === 'cancelled') return
    if (run.status !== 'queued')
      throw new HttpError(
        409,
        'Only queued runs can be cancelled. Use Stop run for work in progress.',
      )
    this.recordRunChange(
      id,
      { runId, kind: 'cancelled', text: 'Cancelled before execution.' },
      (item) => ({ ...item, status: 'cancelled' }),
    )
  }

  private startNext(id: string) {
    const state = this.store.get(id)
    if (state.runs.some(runInProgress)) return
    const run = state.runs.find((item) => item.status === 'queued')
    if (!run) return

    const repository = state.session.repositories[0] ?? null
    const title = [...run.prompt.split(/\s+/).filter(Boolean).join(' ')]
      .slice(0, mockSummaryTitleLimit)
      .join('')
    this.store.put({ ...state, summary: { title, content: state.summary?.content ?? '' } })
    if (title !== state.summary?.title) this.store.summaryUpdated(id, null)
    this.recordRunChange(id, { runId: run.id, kind: 'started', text: 'Run started.' }, (item) => ({
      ...item,
      status: 'running',
    }))
    this.store.record(id, { runId: run.id, kind: 'inference_started', text: 'started' })
    this.store.record(id, { runId: run.id, kind: 'inference_finished', text: 'completed' })
    const shellCallId = crypto.randomUUID()
    this.store.record(id, {
      runId: run.id,
      kind: 'tool_call',
      toolState: 'queued',
      text: 'shell',
      repository,
      detail: JSON.stringify({ command: 'git status --short', repository }),
      toolCallId: shellCallId,
    })
    this.store.record(id, {
      runId: run.id,
      kind: 'tool_started',
      toolState: 'running',
      text: 'shell',
      repository,
      toolCallId: shellCallId,
    })
    setTimeout(() => {
      const current = this.store.find(id)
      const running = current?.runs.find((item) => item.id === run.id)
      if (!current || running?.status !== 'running') return
      for (const instruction of running.followUps.filter((item) => !item.delivered)) {
        this.recordRunChange(
          id,
          { runId: run.id, kind: 'follow_up_delivered', text: '', detail: instruction.id },
          (item) => ({
            ...item,
            followUps: item.followUps.map((entry) =>
              entry.id === instruction.id ? { ...entry, delivered: true } : entry,
            ),
          }),
        )
      }
      this.store.record(id, {
        runId: run.id,
        kind: 'tool_result',
        toolState: 'completed',
        text: 'shell',
        repository,
        detail: JSON.stringify({ exit_code: 0, stdout: '', stderr: '' }),
        toolCallId: shellCallId,
      })
      const previouslyRecorded = current.events.some(
        (event) => event.kind === 'diff' && event.repository === repository,
      )
      this.store.record(id, {
        runId: run.id,
        kind: 'diff',
        text: 'diff --git a/README.md b/README.md\n--- a/README.md\n+++ b/README.md\n@@ -0,0 +1 @@\n+ Sample workspace change\n',
        repository,
      })
      this.store.record(id, {
        runId: run.id,
        kind: 'run_diff',
        text: '',
        repository,
        detail: previouslyRecorded ? null : 'workspace',
      })
      const [first, next] = publicationScript(current, running).map((proposal) => ({
        ...proposal,
        id: crypto.randomUUID(),
      }))
      if (next) this.afterPush.set(run.id, next)
      if (first) this.propose(id, first)
      else this.complete(id, run.id)
    }, simulatedRunDelayMs)
  }

  private recordRunChange(
    id: string,
    event: NewSessionEvent,
    update: (run: StoredRun) => StoredRun,
  ) {
    const runs = this.store.get(id).runs.map((run) => (run.id === event.runId ? update(run) : run))
    this.store.record(id, event, runs)
  }

  private complete(id: string, runId: string) {
    this.store.record(id, { runId, kind: 'inference_started', text: 'started' })
    this.store.record(id, { runId, kind: 'inference_finished', text: 'completed' })
    this.recordRunChange(
      id,
      {
        runId,
        kind: 'completed',
        text: 'Mock run completed. No real VM or GitHub request was used.',
      },
      (run) => ({
        ...run,
        status: 'completed',
        summary: {
          title: 'Mock run summary',
          content: 'Completed: ' + run.prompt,
        },
      }),
    )
    this.store.summaryUpdated(id, runId)
    const detail = this.store.get(id)
    this.store.put({
      ...detail,
      summary: {
        title: detail.summary?.title ?? null,
        content: 'Mock run completed. No real VM or GitHub request was used.',
      },
    })
    this.store.summaryUpdated(id, null)
    this.startNext(id)
  }

  finishProposal(id: string, proposal: StoredPublication, allowed: boolean) {
    const next = this.afterPush.get(proposal.runId)
    this.afterPush.delete(proposal.runId)
    if (allowed) {
      this.publish(id, proposal)
      if (next) {
        this.propose(id, next)
        return
      }
    } else this.store.record(id, { runId: proposal.runId, kind: 'text', text: 'Operation denied.' })
    this.complete(id, proposal.runId)
  }

  private publish(id: string, proposal: StoredPublication) {
    const { runId, repository, action, title, commit } = proposal
    if (action === 'push') {
      const state = this.store.get(id)
      this.store.put({ ...state, remoteHeads: { ...state.remoteHeads, [repository]: commit } })
    } else if (action === 'pull_request') {
      const detail = this.store.get(id)
      const targets = managedTargets(detail.session)
      if (!targets.some((target) => target.repository === repository && target.number === 1))
        this.store.put({
          ...detail,
          session: {
            ...detail.session,
            managedTargets: [...targets, { repository, number: 1 }],
          },
        })
    }
    this.store.record(id, {
      runId,
      kind: 'text',
      text:
        action === 'push'
          ? 'Mock push completed.'
          : `[${title ?? 'Pull request'}](https://github.com/${repository}/pull/1)`,
    })
  }

  private propose(id: string, proposal: StoredPublication) {
    const allowed = this.access.propose(id, proposal, this.store.get(id))
    if (allowed !== undefined) this.finishProposal(id, proposal, allowed)
  }

  forgetSubmissions(id: string) {
    for (const key of this.submissions.keys())
      if (key.startsWith(`${id}:`)) this.submissions.delete(key)
  }
}
