import type { ComponentProps, CSSProperties, ReactNode } from 'react'
import { cn } from './cn.js'

export function SplitPane({
  mode,
  secondaryWidth,
  secondary,
  handle,
  primaryClassName,
  className,
  style,
  children,
  ...props
}: ComponentProps<'div'> & {
  mode: 'closed' | 'split' | 'full'
  secondaryWidth: number
  secondary: ReactNode
  handle?: ReactNode
  primaryClassName?: string
}) {
  return (
    <div
      data-slot="split-pane"
      data-mode={mode}
      className={cn('ui-split-pane', className)}
      style={{ ...style, '--split-pane-size': secondaryWidth + 'px' } as CSSProperties}
      {...props}
    >
      <div data-slot="split-pane-primary" className={primaryClassName} inert={mode === 'full'}>
        {children}
      </div>
      {mode === 'split' && handle}
      <div data-slot="split-pane-secondary" hidden={mode === 'closed'}>
        {secondary}
      </div>
    </div>
  )
}
