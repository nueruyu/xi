import type { ControlProps } from '../foundation/index.js'
import type { ComponentProps, CSSProperties, ReactNode } from 'react'

export function SplitPane({
  mode,
  secondaryWidth,
  secondary,
  handle,
  children,
  ...props
}: ControlProps<ComponentProps<'div'>> & {
  mode: 'closed' | 'split' | 'full'
  secondaryWidth: number
  secondary: ReactNode
  handle?: ReactNode
}) {
  return (
    <div
      data-slot="split-pane"
      data-mode={mode}
      className="ui-split-pane"
      style={{ '--split-pane-size': secondaryWidth + 'px' } as CSSProperties}
      {...props}
    >
      <div data-slot="split-pane-primary" inert={mode === 'full'}>
        {children}
      </div>
      {mode === 'split' && handle}
      <div data-slot="split-pane-secondary" hidden={mode === 'closed'}>
        {secondary}
      </div>
    </div>
  )
}
