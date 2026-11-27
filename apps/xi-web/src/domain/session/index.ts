export interface Session {
  readonly id: string
  readonly environmentId: string
  readonly environmentName: string
  readonly repositories: readonly string[]
  readonly title: string
  readonly createdAt: string
  readonly deleting: boolean
}
