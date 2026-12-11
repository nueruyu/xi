import { createStore, type StoreApi } from 'zustand/vanilla'
import { applyDeliveryOutcome, type InstructionDraft } from './instruction-draft'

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
      getSessionStore(sessionId).setState(
        (current) => applyDeliveryOutcome(current, submissionId, outcome),
        true,
      )
    },
    append(sessionId: string, prompt: string) {
      getSessionStore(sessionId).setState((current) => {
        if (current?.attemptedRun !== undefined) return current
        return newDraft(current?.text ? current.text + '\n\n' + prompt : prompt)
      }, true)
    },
    recordDeliveryAttempt(
      sessionId: string,
      submissionId: string,
      attemptedRun: string | null,
      modelProfile?: InstructionDraft['modelProfile'],
    ) {
      getSessionStore(sessionId).setState(
        (current) =>
          current?.submissionId === submissionId
            ? { ...current, attemptedRun, modelProfile }
            : current,
        true,
      )
    },
    setText(sessionId: string, text: string) {
      getSessionStore(sessionId).setState((current) => {
        if (current?.text === text) return current
        return newDraft(text)
      }, true)
    },
  }
}

export type InstructionDraftStore = ReturnType<typeof createInstructionDraftStore>
