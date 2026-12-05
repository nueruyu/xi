import type { ControlProps } from '../foundation/index.js'
import type { ComponentProps } from 'react'

export function PreformattedText({
  variant = 'plain',
  ...props
}: ControlProps<ComponentProps<'pre'>> & { variant?: 'plain' | 'surface' }) {
  return (
    <pre
      data-slot="preformatted-text"
      data-variant={variant}
      className="ui-preformatted"
      {...props}
    />
  )
}
