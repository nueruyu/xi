import type { SessionListItem } from '@/domain/session'

export function matchingSessions(sessions: readonly SessionListItem[], query: string) {
  const terms = query.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean)
  return sessions.filter((session) => {
    const text = [session.title, session.environmentName, ...session.repositories]
      .join(' ')
      .toLocaleLowerCase()
    return terms.every((term) => text.includes(term))
  })
}
