export function legacyPolicy(text: string, hosts: readonly string[]) {
  return (
    text +
    (text ? '\n' : '') +
    '[network.allowed_https_hosts]\ninherit = false\nadd = ' +
    JSON.stringify(hosts) +
    '\n'
  )
}
