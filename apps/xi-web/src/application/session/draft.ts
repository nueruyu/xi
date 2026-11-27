import { useEffect, useState } from 'react'

export function useSessionDraft(sessionId: string) {
  const key = `xi.session-draft.${sessionId}`
  const [text, setText] = useState(() => {
    try { return window.sessionStorage.getItem(key) ?? '' }
    catch { return '' }
  })

  useEffect(() => {
    try {
      if (text) window.sessionStorage.setItem(key, text)
      else window.sessionStorage.removeItem(key)
    } catch {
      // The in-memory draft still works when storage is unavailable.
    }
  }, [key, text])

  return [text, setText] as const
}
