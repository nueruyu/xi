import { createStore, type StoreApi } from 'zustand/vanilla'
import { afterDelivery, type InstructionDraft } from './instruction-draft'

interface DraftStorage {
  load(sessionId: string): InstructionDraft | null
  save(sessionId: string, draft: InstructionDraft | null): void
}

// A response can arrive after the original composer unmounts. Keep one draft
// per session for the lifetime of the application.
export function createInstructionDrafts(storage: DraftStorage, newSubmissionId: () => string) {
  const stores = new Map<string, StoreApi<InstructionDraft | null>>()

  function store(sessionId: string) {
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
    store,
    settle(sessionId: string, submissionId: string, outcome: 'delivered' | 'rejected') {
      store(sessionId).setState((current) => afterDelivery(current, submissionId, outcome), true)
    },
    append(sessionId: string, prompt: string) {
      store(sessionId).setState((current) => {
        if (current?.attemptedRun !== undefined) return current
        return newDraft(current?.text ? current.text + '\n\n' + prompt : prompt)
      }, true)
    },
    rememberDelivery(sessionId: string, submissionId: string, attemptedRun: string | null) {
      store(sessionId).setState(
        (current) =>
          current?.submissionId === submissionId ? { ...current, attemptedRun } : current,
        true,
      )
    },
    setText(sessionId: string, text: string) {
      store(sessionId).setState((current) => {
        if (current?.text === text) return current
        return newDraft(text)
      }, true)
    },
  }
}

export type InstructionDrafts = ReturnType<typeof createInstructionDrafts>
