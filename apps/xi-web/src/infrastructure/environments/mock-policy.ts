import { parse } from 'smol-toml'

const pushScopes = new Set(['session_branch', 'other_branches'])

type Decision = 'allow' | 'ask' | 'deny'

function table(value: unknown, key: string): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value) || value instanceof Date)
    throw new Error(key + ': expected a table.')
  return value as Record<string, unknown>
}

export function parsePolicy(text: string, repositories: readonly string[]) {
  const result = new Map<string, Map<string, Decision>>()
  const root = parse(text)
  for (const key of Object.keys(root))
    if (key !== 'repositories' && key !== 'network') throw new Error('Unknown policy key: ' + key)
  for (const [slug, value] of Object.entries(table(root.repositories ?? {}, 'repositories'))) {
    if (!repositories.includes(slug)) throw new Error('Repository is not registered: ' + slug)
    const rules = new Map<string, Decision>()
    const add = (key: string, v: unknown) => {
      if (v !== 'allow' && v !== 'ask' && v !== 'deny')
        throw new Error(slug + '.' + key + ': expected allow, ask or deny.')
      rules.set(key, v)
    }
    for (const [key, item] of Object.entries(table(value, slug))) {
      if (key === 'read' || key === 'create_pull_request') {
        add(key, item)
        continue
      }
      if (key !== 'push') throw new Error('Unknown operation: ' + key)
      for (const [scope, decision] of Object.entries(table(item, 'push'))) {
        if (!pushScopes.has(scope)) throw new Error('Unknown push scope: ' + scope)
        add('push.' + scope, decision)
      }
    }
    result.set(slug, rules)
  }
  return result
}
