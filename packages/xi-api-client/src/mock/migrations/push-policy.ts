import { parse, stringify } from 'smol-toml'

// Frozen conversion for the version 2 mock documents.
export function migratePushPolicy(text: string): string {
  const document = parse(text)
  type Repositories = Record<string, { push?: Record<string, unknown> }>
  const repositories = document.repositories as Repositories | undefined
  let changed = false
  for (const repository of Object.values(repositories ?? {})) {
    const push = repository.push
    if (!push) continue
    for (const [oldKey, newKey] of [
      ['session_branch', 'managed'],
      ['other_branches', 'other'],
    ]) {
      if (!Object.hasOwn(push, oldKey)) continue
      const previous = push[oldKey]
      if (!Object.hasOwn(push, newKey))
        push[newKey] = oldKey === 'session_branch' && previous === 'allow' ? 'ask' : previous
      delete push[oldKey]
      changed = true
    }
  }
  return changed ? stringify(document) : text
}
