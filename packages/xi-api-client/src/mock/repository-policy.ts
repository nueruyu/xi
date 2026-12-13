import { parse } from 'smol-toml'
import { webResearchPolicy } from '@xi/shared/network-policy'

import type { ApiSchemas } from '../api.js'

type Rule = ApiSchemas['RepositoryRuleResolutionDTO']['operation']
type Decision = 'allow' | 'ask' | 'deny'

export const repositoryDefaults: Record<Rule, Decision | null> = {
  read: 'allow',
  'push.managed': null,
  'push.create': 'ask',
  'push.other': 'deny',
  create_pull_request: null,
  'pull_request.write.managed': null,
  'pull_request.write.other': 'deny',
  'pull_request.merge': 'deny',
  'issue.write': null,
  'comment.write': null,
}
const operations = new Set<string>(Object.keys(repositoryDefaults))

function table(value: unknown, key: string): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value) || value instanceof Date)
    throw new Error(key + ': expected a table.')
  return value as Record<string, unknown>
}

export function parsePolicy(text: string, repositories: readonly string[]) {
  const result = new Map<string, Map<string, Decision>>()
  const root = parse(text)
  webResearchPolicy(text)
  for (const [slug, value] of Object.entries(table(root.repositories ?? {}, 'repositories'))) {
    if (!repositories.includes(slug)) throw new Error('Repository is not registered: ' + slug)
    const rules = new Map<string, Decision>()
    const add = (key: string, v: unknown) => {
      if (v !== 'allow' && v !== 'ask' && v !== 'deny')
        throw new Error(slug + '.' + key + ': expected allow, ask or deny.')
      rules.set(key, v)
    }
    function walk(entries: Record<string, unknown>, prefix = '') {
      for (const [key, item] of Object.entries(entries)) {
        const path = prefix ? prefix + '.' + key : key
        if (operations.has(path)) add(path, item)
        else if ([...operations].some((operation) => operation.startsWith(path + '.')))
          walk(table(item, path), path)
        else throw new Error('Unknown operation: ' + path)
      }
    }
    walk(table(value, slug))
    result.set(slug, rules)
  }
  return result
}
