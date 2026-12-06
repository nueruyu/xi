import type { ConfigResolution, ConfigScope } from './index'

function sortedHosts(hosts: readonly string[]) {
  return [...new Set(hosts)].sort()
}

// Compare the selected layer, not just its effective access. Explicit overrides
// and inheritance may have different behavior when the parent changes.
function configValues(resolution: ConfigResolution, scope: ConfigScope) {
  const network = resolution.network[scope]
  const research = resolution.web_research[scope]
  const repositories = resolution.repositories.flatMap((rule) => {
    const decision = rule[scope]
    return decision === null ? [] : [[rule.repository, rule.operation, decision]]
  })
  return {
    network: network
      ? {
          inherit: network.inherit,
          add: sortedHosts(network.add),
          remove: sortedHosts(network.remove),
        }
      : null,
    research: research
      ? { mode: research.mode, allowedHosts: sortedHosts(research.allowed_hosts) }
      : null,
    repositories: repositories.sort((a, b) => JSON.stringify(a).localeCompare(JSON.stringify(b))),
  }
}

export function sameConfig(a: ConfigResolution, b: ConfigResolution, scope: ConfigScope) {
  return JSON.stringify(configValues(a, scope)) === JSON.stringify(configValues(b, scope))
}
