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
