import { useEffect, useState } from 'react'

export interface InstructionDraft {
  text: string
  submissionId: string
}

const draftKey = (sessionId: string) => `xi.session-draft.${sessionId}`

function loadDraft(sessionId: string): InstructionDraft | null {
  try {
    const value = window.sessionStorage.getItem(draftKey(sessionId))
    if (!value) return null
    try {
      const parsed: unknown = JSON.parse(value)
      if (parsed && typeof parsed === 'object' && 'text' in parsed &&
          typeof parsed.text === 'string' && 'submissionId' in parsed &&
          typeof parsed.submissionId === 'string') {
        return { text: parsed.text, submissionId: parsed.submissionId }
      }
    } catch {
      // Drafts written before submission IDs were introduced are plain text.
    }
    return { text: value, submissionId: crypto.randomUUID() }
  } catch {
    return null
  }
}

export function clearStoredSubmission(sessionId: string, submissionId: string) {
  try {
    if (loadDraft(sessionId)?.submissionId === submissionId) {
      window.sessionStorage.removeItem(draftKey(sessionId))
    }
  } catch {
    // Clearing an unavailable store must not affect a completed submission.
  }
}

export function useSessionDraft(sessionId: string) {
  const [draft, setDraft] = useState(() => loadDraft(sessionId))

  useEffect(() => {
    try {
      if (draft) window.sessionStorage.setItem(draftKey(sessionId), JSON.stringify(draft))
      else window.sessionStorage.removeItem(draftKey(sessionId))
    } catch {
      // The in-memory draft still works when storage is unavailable.
    }
  }, [sessionId, draft])

  return {
    draft,
    setText(text: string) {
      setDraft((current) => current?.text === text
        ? current
        : text ? { text, submissionId: crypto.randomUUID() } : null)
    },
    clear(submissionId: string) {
      setDraft((current) => current?.submissionId === submissionId ? null : current)
    },
  }
}
