import type { ReactNode } from 'react'

export type AppearanceProps = 'className' | 'style' | 'primaryClassName'

export type OwnedAppearance<P> = P extends object
  ? Omit<P, AppearanceProps> & { [K in AppearanceProps]?: never }
  : P

// Internal composition may use styles; the public component contract does not.
// Keep component identity (including refs and React's reconciliation) unchanged.
export function ownedAppearance<P extends object>(
  component: (props: P) => ReactNode,
): (props: OwnedAppearance<P>) => ReactNode {
  return component as (props: OwnedAppearance<P>) => ReactNode
}
