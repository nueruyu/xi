import { ArrowRight } from 'lucide-react'
import type { ReactNode } from 'react'

export function ChangeComparison({ before, after }: { before: ReactNode; after: ReactNode }) {
  return (
    <div data-slot="change-comparison">
      <div data-slot="change-value">
        <small>Before</small>
        {before}
      </div>
      <ArrowRight aria-hidden="true" />
      <div data-slot="change-value">
        <small>After</small>
        {after}
      </div>
    </div>
  )
}
