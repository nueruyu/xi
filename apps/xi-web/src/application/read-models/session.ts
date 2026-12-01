export interface SessionPolicy {
  environment: string
  inheritedHosts: readonly string[]
  session: string
}
