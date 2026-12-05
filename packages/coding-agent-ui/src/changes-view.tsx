import type { ComponentProps, ReactNode } from 'react'
import { Grid } from './layout.js'
import { SelectTrigger } from './select.js'

export function ChangesView({ children }: { children: ReactNode }) {
  return <Grid className="changes-feed">{children}</Grid>
}

export function ChangeScopeSelect(
  props: Omit<ComponentProps<typeof SelectTrigger>, 'className' | 'style' | 'size'>,
) {
  return <SelectTrigger className="change-scope" size="sm" {...props} />
}

export function RepositoryChanges({
  repository,
  children,
}: {
  repository: string
  children: ReactNode
}) {
  return (
    <section className="diff">
      <h2>{repository}</h2>
      {children}
    </section>
  )
}

export function ChangeError({ children }: { children: ReactNode }) {
  return (
    <p className="change-notice" role="alert">
      {children}
    </p>
  )
}
