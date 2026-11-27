export interface Environment {
  readonly id: string
  readonly name: string
  readonly image: string
  readonly repositories: readonly string[]
}
