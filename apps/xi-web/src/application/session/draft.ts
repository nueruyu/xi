import { createStore, useStore, type StoreApi } from 'zustand'

export interface InstructionDraft {
  text: string
  submissionId: string
  // Undefined until sent. Null queues a run; a run ID delivers a follow-up.
  attemptedRun?: string | null
}

const draftKey = (sessionId: string) => `xi.session-draft.${sessionId}`

function loadDraft(sessionId: string): InstructionDraft | null {
  try {
    const value = window.sessionStorage.getItem(draftKey(sessionId))
    if (!value) return null
    try {
      const parsed: unknown = JSON.parse(value)
      if (
        parsed &&
        typeof parsed === 'object' &&
        'text' in parsed &&
        typeof parsed.text === 'string' &&
        'submissionId' in parsed &&
        typeof parsed.submissionId === 'string'
      ) {
        const attemptedRun =
          'attemptedRun' in parsed &&
          (parsed.attemptedRun === null || typeof parsed.attemptedRun === 'string')
            ? parsed.attemptedRun
            : undefined
        return { text: parsed.text, submissionId: parsed.submissionId, attemptedRun }
      }
    } catch {
      // Drafts written before submission IDs were introduced are plain text.
    }
    return { text: value, submissionId: crypto.randomUUID() }
  } catch {
    return null
  }
}

function storeDraft(sessionId: string, draft: InstructionDraft | null) {
  try {
    if (draft) window.sessionStorage.setItem(draftKey(sessionId), JSON.stringify(draft))
    else window.sessionStorage.removeItem(draftKey(sessionId))
  } catch {
    // The in-memory draft still works when storage is unavailable.
  }
}

// A response can arrive after the original composer unmounts. Keep one draft
// per session in this tab, and persist changes for reloads.
const stores = new Map<string, StoreApi<InstructionDraft | null>>()

function draftStore(sessionId: string) {
  const existing = stores.get(sessionId)
  if (existing) return existing
  const store = createStore<InstructionDraft | null>(() => loadDraft(sessionId))
  store.subscribe((draft) => storeDraft(sessionId, draft))
  stores.set(sessionId, store)
  return store
}

export function settleDraft(
  sessionId: string,
  submissionId: string,
  outcome: 'delivered' | 'rejected',
) {
  draftStore(sessionId).setState((current) => {
    if (current?.submissionId !== submissionId) return current
    return outcome === 'delivered' ? null : { ...current, attemptedRun: undefined }
  }, true)
}

export function useSessionDraft(sessionId: string) {
  const store = draftStore(sessionId)
  const draft = useStore(store)
  return {
    draft,
    rememberDelivery(submissionId: string, attemptedRun: string | null) {
      store.setState(
        (current) =>
          current?.submissionId === submissionId ? { ...current, attemptedRun } : current,
        true,
      )
    },
    setText(text: string) {
      store.setState(
        (current) =>
          current?.text === text
            ? current
            : text
              ? { text, submissionId: crypto.randomUUID() }
              : null,
        true,
      )
    },
  }
}
