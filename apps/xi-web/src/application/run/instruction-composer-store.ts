import { createStore, type StoreApi } from 'zustand/vanilla'
import { defaultModelProfile, type ModelProfile } from '@/domain/run'
import { resolveDeliveryTarget, type InstructionDraft } from './instruction-draft'

export interface InstructionComposerState {
  readonly modelProfile: ModelProfile
  readonly draft: InstructionDraft | null
}

interface InstructionComposerStorage {
  load(sessionId: string): InstructionComposerState | null
  save(sessionId: string, state: InstructionComposerState): void
}

// Session state outlives individual composer instances and delivery requests.
export function createInstructionComposerStore(
  storage: InstructionComposerStorage,
  newSubmissionId: () => string,
) {
  const stores = new Map<string, StoreApi<InstructionComposerState>>()

  function getSessionStore(sessionId: string) {
    const existing = stores.get(sessionId)
    if (existing) return existing
    const store = createStore<InstructionComposerState>(
      () => storage.load(sessionId) ?? { modelProfile: defaultModelProfile, draft: null },
    )
    store.subscribe((state) => storage.save(sessionId, state))
    stores.set(sessionId, store)
    return store
  }

  function newDraft(text: string): InstructionDraft | null {
    return text ? { text, submissionId: newSubmissionId() } : null
  }

  return {
    getSessionStore,
    recordDeliveryOutcome(
      sessionId: string,
      submissionId: string,
      outcome: 'delivered' | 'rejected',
    ) {
      getSessionStore(sessionId).setState((state) => {
        const draft = state.draft
        if (draft?.submissionId !== submissionId) return state
        return {
          ...state,
          draft: outcome === 'delivered' ? null : { ...draft, attemptedRun: undefined },
        }
      }, true)
    },
    append(sessionId: string, prompt: string) {
      getSessionStore(sessionId).setState((state) => {
        const draft = state.draft
        if (draft?.attemptedRun !== undefined) return state
        return { ...state, draft: newDraft(draft?.text ? draft.text + '\n\n' + prompt : prompt) }
      }, true)
    },
    recordDeliveryAttempt(sessionId: string, submissionId: string, requestedRun: string | null) {
      const store = getSessionStore(sessionId)
      const state = store.getState()
      const draft = state.draft
      if (draft?.submissionId !== submissionId) return null
      const runId = resolveDeliveryTarget(draft, requestedRun)
      if (draft.attemptedRun === undefined) {
        store.setState({ ...state, draft: { ...draft, attemptedRun: runId } }, true)
      }
      return { draft, runId, modelProfile: state.modelProfile }
    },
    setModelProfile(sessionId: string, modelProfile: ModelProfile) {
      getSessionStore(sessionId).setState((state) => {
        if (state.draft?.attemptedRun !== undefined || state.modelProfile === modelProfile) {
          return state
        }
        return { modelProfile, draft: state.draft ? newDraft(state.draft.text) : null }
      }, true)
    },
    setText(sessionId: string, text: string) {
      getSessionStore(sessionId).setState((state) => {
        if ((state.draft?.text ?? '') === text) return state
        return { ...state, draft: newDraft(text) }
      }, true)
    },
  }
}

export type InstructionComposerStore = ReturnType<typeof createInstructionComposerStore>
