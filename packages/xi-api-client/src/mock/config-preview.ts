import {
  allowedHttpsHosts,
  defaultHttpsHosts,
  normalizeHttpsHosts,
  webResearchPolicy,
} from '@xi/shared/network-policy'
import { parse, stringify } from 'smol-toml'
import type { ApiSchemas } from '../api.js'
import { HttpError } from '../http.js'
import type { StoredPolicy } from './models.js'
import { parsePolicy } from './repository-policy.js'

type Edit = ApiSchemas['TomlEditDTO']
type Preview = ApiSchemas['EnvironmentConfigPreviewResponse']
type Resolution = ApiSchemas['EnvironmentConfigResolutionDTO']
type NetworkPolicy = ApiSchemas['NetworkPolicyDTO']
type HostAccess = ApiSchemas['HttpsHostAccessDTO']
type Research = ApiSchemas['WebResearchPolicyDTO']
type Rule = ApiSchemas['RepositoryRuleResolutionDTO']

const repositoryDefaults: Record<Rule['operation'], Rule['default'] | null> = {
  read: 'allow',
  'push.session_branch': null,
  'push.other_branches': 'deny',
  create_pull_request: null,
  'pull_request.write.managed': null,
  'pull_request.write.other': 'deny',
  'pull_request.merge': 'deny',
  'issue.write': null,
  'comment.write': null,
}
const defaultResearch: Research = { mode: 'public', allowed_hosts: [] }

function table(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value) || value instanceof Date)
    throw new Error('Expected a TOML table.')
  return value as Record<string, unknown>
}

// Only the mock serializes a parsed document; production uses tomlkit to retain trivia.
function editDocument(text: string, edits: readonly Edit[]) {
  if (!edits.length) return text
  const document = parse(text)
  for (const edit of edits) {
    const key = edit.path.at(-1)
    if (!key || edit.path.some((part) => !part)) throw new Error('Expected a key path.')
    if (edit.op === 'set' ? edit.value == null : edit.value != null)
      throw new Error('Invalid edit value.')
    let parent: Record<string, unknown> | undefined = document
    for (const part of edit.path.slice(0, -1)) {
      if (!Object.hasOwn(parent, part)) {
        if (edit.op === 'remove') {
          parent = undefined
          break
        }
        Object.defineProperty(parent, part, { value: {}, enumerable: true, configurable: true })
      }
      parent = table(parent[part])
    }
    if (!parent) continue
    if (edit.op === 'remove') delete parent[key]
    else
      Object.defineProperty(parent, key, {
        value: edit.value,
        enumerable: true,
        configurable: true,
        writable: true,
      })
  }
  return stringify(document)
}

function network(text: string): NetworkPolicy {
  const root = parse(text)
  const section = table(table(root.network ?? {}).allowed_https_hosts ?? {})
  return {
    inherit: section.inherit !== false,
    add: normalizeHttpsHosts((section.add ?? []) as string[]),
    remove: normalizeHttpsHosts((section.remove ?? []) as string[]),
  }
}

function research(text: string): Research | null {
  if (parse(text).web_research === undefined) return null
  const policy = webResearchPolicy(text)
  return {
    mode: policy.mode,
    allowed_hosts: policy.mode === 'allowlist' ? [...policy.allowedHosts] : [],
  }
}

function networkResolution(environmentText: string, sessionText?: string, snapshot?: StoredPolicy) {
  const defaults = [...defaultHttpsHosts]
  const environment = network(environmentText)
  const environmentHosts = snapshot?.inheritedHosts ?? allowedHttpsHosts(environmentText, defaults)
  const session = sessionText === undefined ? null : network(sessionText)
  const effectiveHosts =
    sessionText === undefined ? environmentHosts : allowedHttpsHosts(sessionText, environmentHosts)
  const sources = new Map<string, HostAccess['source']>(defaults.map((host) => [host, 'default']))
  function apply(policy: NetworkPolicy, parent: readonly string[], source: HostAccess['source']) {
    for (const host of [...(policy.inherit ? [] : parent), ...policy.add, ...policy.remove])
      sources.set(host, source)
  }
  apply(environment, defaults, 'environment')
  for (const host of environmentHosts) if (!sources.has(host)) sources.set(host, 'environment')
  if (session) apply(session, environmentHosts, 'session')
  return {
    default_hosts: defaults,
    environment,
    session,
    environment_hosts: environmentHosts,
    effective_hosts: effectiveHosts,
    hosts: [...sources].map(([host, source]) => ({
      host,
      source,
      allowed: effectiveHosts.includes(host),
    })),
  }
}

function repositoryRules(
  environmentText: string,
  sessionText: string | undefined,
  repositories: readonly string[],
): Rule[] {
  const environment = parsePolicy(environmentText, repositories)
  const session = sessionText === undefined ? null : parsePolicy(sessionText, repositories)
  return repositories.flatMap((repository) =>
    (Object.keys(repositoryDefaults) as Rule['operation'][]).map((operation) => {
      const inherited = environment.get(repository)?.get(operation) ?? null
      const override = session?.get(repository)?.get(operation) ?? null
      const decision = override ?? inherited ?? repositoryDefaults[operation]
      return {
        repository,
        operation,
        default: repositoryDefaults[operation] ?? 'ask',
        environment: inherited,
        session: override,
        effective: decision ?? 'ask',
        can_grant: decision === null,
        source: override !== null ? 'session' : inherited !== null ? 'environment' : 'default',
      }
    }),
  )
}

export function configPreview(
  body: ApiSchemas['PreviewSessionConfigRequest'],
  repositories: readonly string[],
  snapshot?: StoredPolicy,
): Preview {
  try {
    const text = editDocument(body.text, body.edits ?? [])
    const environmentText = snapshot?.environment ?? text
    const sessionText = snapshot ? text : undefined
    const rules = repositoryRules(environmentText, sessionText, repositories)
    const network = networkResolution(environmentText, sessionText, snapshot)
    // Validate even when the stored environment hosts are used as the parent.
    allowedHttpsHosts(environmentText)
    const environment = research(environmentText)
    const session = sessionText === undefined ? null : research(sessionText)
    const resolution: Resolution = {
      network,
      web_research: {
        default: defaultResearch,
        environment,
        session,
        effective: session ?? environment ?? defaultResearch,
        source: session ? 'session' : environment ? 'environment' : 'default',
      },
      repositories: rules,
    }
    return { text, resolution }
  } catch (error) {
    throw new HttpError(422, error instanceof Error ? error.message : 'Invalid configuration.')
  }
}
