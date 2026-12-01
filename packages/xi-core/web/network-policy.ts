import { parse } from 'smol-toml'
import defaults from '../src/xi_core/domain/environment-defaults.json' with { type: 'json' }

const maxHttpsHosts = 64
const maxHostnameLength = 253
// Each DNS label is at most 63 ASCII characters and cannot start or end with a hyphen.
const dnsLabel = /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/

function isExactHostname(host: string) {
  const parts = host.split('.')
  return (
    host.length <= maxHostnameLength &&
    parts.length >= 2 &&
    !/^\d+$/.test(parts.at(-1)!) &&
    parts.every((part) => dnsLabel.test(part))
  )
}

export function normalizeHttpsHosts(input: readonly string[]) {
  const hosts = [...new Set(input.map((host) => host.trim().toLowerCase()))]
  if (hosts.length > maxHttpsHosts || !hosts.every(isExactHostname))
    throw new Error('Enter exact HTTPS hostnames such as pypi.org, without URLs or wildcards.')
  return hosts
}

export const defaultHttpsHosts: readonly string[] = defaults.httpsHosts
export const defaultEnvironmentImage = defaults.image

function table(value: unknown, keys: string[], path: string): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value) || value instanceof Date)
    throw new Error(path + ': expected a TOML table.')
  for (const key of Object.keys(value))
    if (!keys.includes(key)) throw new Error('Unknown policy key: ' + path + '.' + key)
  return value as Record<string, unknown>
}

function hostList(value: unknown): string[] {
  if (!Array.isArray(value) || !value.every((item): item is string => typeof item === 'string'))
    throw new Error('Expected an array of exact HTTPS hostnames.')
  return normalizeHttpsHosts(value)
}

function parsePolicyDocument(text: string) {
  return table(parse(text), ['repositories', 'network', 'web_research'], 'policy')
}

type WebResearchPolicy =
  { mode: 'public' | 'disabled' } | { mode: 'allowlist'; allowedHosts: readonly string[] }

function parseWebResearch(value: unknown): WebResearchPolicy | undefined {
  if (value === undefined) return undefined
  const section = table(value, ['mode', 'allowed_hosts'], 'web_research')
  const mode = section.mode
  if (mode === 'allowlist') {
    const allowedHosts = hostList(section.allowed_hosts)
    if (!allowedHosts.length) throw new Error('web_research.allowed_hosts must contain a hostname.')
    return { mode, allowedHosts }
  }
  if (mode !== 'public' && mode !== 'disabled')
    throw new Error('web_research.mode must be public, allowlist, or disabled.')
  if ('allowed_hosts' in section)
    throw new Error('web_research.allowed_hosts requires allowlist mode.')
  return { mode }
}

export function webResearchPolicy(text: string, inheritedText = ''): WebResearchPolicy {
  return (
    parseWebResearch(parsePolicyDocument(text).web_research) ??
    parseWebResearch(parsePolicyDocument(inheritedText).web_research) ?? { mode: 'public' }
  )
}

export function allowedHttpsHosts(text: string, parent: readonly string[] = defaultHttpsHosts) {
  const root = parsePolicyDocument(text)
  const network = table(root.network ?? {}, ['allowed_https_hosts'], 'network')
  const hosts = table(
    network.allowed_https_hosts ?? {},
    ['inherit', 'add', 'remove'],
    'network.allowed_https_hosts',
  )
  if (hosts.inherit !== undefined && typeof hosts.inherit !== 'boolean')
    throw new Error('Expected inherit to be a boolean.')
  const add = hostList(hosts.add ?? [])
  const remove = new Set(hostList(hosts.remove ?? []))
  if (add.some((host) => remove.has(host)))
    throw new Error('A host cannot appear in both add and remove.')
  return normalizeHttpsHosts(
    [...(hosts.inherit === false ? [] : parent), ...add].filter((host) => !remove.has(host)),
  )
}
export function legacyPolicy(text: string, hosts: readonly string[]) {
  return (
    text +
    (text ? '\n' : '') +
    '[network.allowed_https_hosts]\ninherit = false\nadd = ' +
    JSON.stringify(hosts) +
    '\n'
  )
}
