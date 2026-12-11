import { createStore, type StoreApi } from 'zustand/vanilla'
import type { InstructionDraft } from './instruction-draft'

interface InstructionDraftStorage {
  load(sessionId: string): InstructionDraft | null
  save(sessionId: string, draft: InstructionDraft | null): void
}

// A response can arrive after the original composer unmounts. Keep one draft
// per session for the lifetime of the application.
export function createInstructionDraftStore(
  storage: InstructionDraftStorage,
  newSubmissionId: () => string,
) {
  const stores = new Map<string, StoreApi<InstructionDraft | null>>()

  function getSessionStore(sessionId: string) {
    const existing = stores.get(sessionId)
    if (existing) return existing
    const draftStore = createStore<InstructionDraft | null>(() => storage.load(sessionId))
    draftStore.subscribe((draft) => storage.save(sessionId, draft))
    stores.set(sessionId, draftStore)
    return draftStore
  }

  function newDraft(text: string, modelProfile: InstructionDraft['modelProfile']) {
    if (!text && (!modelProfile || modelProfile === 'medium')) return null
    return { text, submissionId: newSubmissionId(), modelProfile }
  }

  return {
    getSessionStore,
    recordDeliveryOutcome(
      sessionId: string,
      submissionId: string,
      outcome: 'delivered' | 'rejected',
    ) {
      getSessionStore(sessionId).setState((current) => {
        if (current?.submissionId !== submissionId) return current
        return outcome === 'delivered'
          ? newDraft('', current.modelProfile)
          : { ...current, attemptedRun: undefined }
      }, true)
    },
    append(sessionId: string, prompt: string) {
      getSessionStore(sessionId).setState((current) => {
        if (current?.attemptedRun !== undefined) return current
        return newDraft(
          current?.text ? current.text + '\n\n' + prompt : prompt,
          current?.modelProfile,
        )
      }, true)
    },
    recordDeliveryAttempt(sessionId: string, submissionId: string, attemptedRun: string | null) {
      getSessionStore(sessionId).setState(
        (current) =>
          current?.submissionId === submissionId && current.attemptedRun === undefined
            ? { ...current, attemptedRun }
            : current,
        true,
      )
    },
    setModelProfile(
      sessionId: string,
      modelProfile: NonNullable<InstructionDraft['modelProfile']>,
    ) {
      getSessionStore(sessionId).setState((current) => {
        if (current?.attemptedRun !== undefined || current?.modelProfile === modelProfile) {
          return current
        }
        return newDraft(current?.text ?? '', modelProfile)
      }, true)
    },
    setText(sessionId: string, text: string) {
      getSessionStore(sessionId).setState((current) => {
        if (current?.text === text) return current
        return newDraft(text, current?.modelProfile)
      }, true)
    },
  }
}

export type InstructionDraftStore = ReturnType<typeof createInstructionDraftStore>
