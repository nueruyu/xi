import {
  createInstructionComposerStore,
  type InstructionComposerState,
  type InstructionDraft,
} from '@/application/run'
import { defaultModelProfile, isModelProfile } from '@/domain/run'

const draftKey = (sessionId: string) => `xi.session-draft.${sessionId}`

function readDraft(value: unknown): InstructionDraft | null {
  if (
    !value ||
    typeof value !== 'object' ||
    !('text' in value) ||
    typeof value.text !== 'string' ||
    !value.text ||
    !('submissionId' in value) ||
    typeof value.submissionId !== 'string'
  ) {
    return null
  }
  const attemptedRun =
    'attemptedRun' in value &&
    (value.attemptedRun === null || typeof value.attemptedRun === 'string')
      ? value.attemptedRun
      : undefined
  return { text: value.text, submissionId: value.submissionId, attemptedRun }
}

function load(sessionId: string): InstructionComposerState | null {
  try {
    const value = window.sessionStorage.getItem(draftKey(sessionId))
    if (!value) return null
    try {
      const parsed: unknown = JSON.parse(value)
      if (parsed && typeof parsed === 'object') {
        const profile = 'modelProfile' in parsed ? parsed.modelProfile : undefined
        const modelProfile = isModelProfile(profile) ? profile : defaultModelProfile
        if ('draft' in parsed) return { modelProfile, draft: readDraft(parsed.draft) }
        // Restore the previous flat draft format, including uncertain deliveries.
        if ('text' in parsed && typeof parsed.text === 'string' && 'submissionId' in parsed) {
          return { modelProfile, draft: readDraft(parsed) }
        }
      }
    } catch {
      // Drafts written before submission IDs were introduced are plain text.
    }
    return {
      modelProfile: defaultModelProfile,
      draft: { text: value, submissionId: crypto.randomUUID() },
    }
  } catch {
    return null
  }
}

function save(sessionId: string, state: InstructionComposerState) {
  try {
    window.sessionStorage.setItem(draftKey(sessionId), JSON.stringify(state))
  } catch {
    // The in-memory state still works when storage is unavailable.
  }
}

export function createBrowserInstructionComposerStore() {
  return createInstructionComposerStore({ load, save }, () => crypto.randomUUID())
}
