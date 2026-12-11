import { createInstructionDraftStore, type InstructionDraft } from '@/application/run'

const draftKey = (sessionId: string) => `xi.session-draft.${sessionId}`

function load(sessionId: string): InstructionDraft | null {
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
        const profile = 'modelProfile' in parsed ? parsed.modelProfile : undefined
        const modelProfile =
          profile === 'low' || profile === 'medium' || profile === 'high' ? profile : undefined
        return { text: parsed.text, submissionId: parsed.submissionId, attemptedRun, modelProfile }
      }
    } catch {
      // Drafts written before submission IDs were introduced are plain text.
    }
    return { text: value, submissionId: crypto.randomUUID() }
  } catch {
    return null
  }
}

function save(sessionId: string, draft: InstructionDraft | null) {
  try {
    if (draft) window.sessionStorage.setItem(draftKey(sessionId), JSON.stringify(draft))
    else window.sessionStorage.removeItem(draftKey(sessionId))
  } catch {
    // The in-memory draft still works when storage is unavailable.
  }
}

export function createBrowserInstructionDraftStore() {
  return createInstructionDraftStore({ load, save }, () => crypto.randomUUID())
}
