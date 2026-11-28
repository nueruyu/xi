export interface Activity {
  readonly id: number
  readonly runId: string
  readonly kind: string
  readonly text: string
  readonly searchCharacters?: string | null
  readonly textDeferred?: boolean
  readonly detailDeferred?: boolean
  readonly toolCallId?: string | null
  readonly observedAt?: string | null
  readonly detail: string | null
  readonly repository: string | null
}

export type MessageRef = number | string
