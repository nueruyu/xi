import type { ControlProps } from '../foundation/index.js'
import type { ComponentProps } from 'react'

export function Input({ ...props }: ControlProps<ComponentProps<'input'>>) {
  return <input data-slot="input" className="ui-input" {...props} />
}

export function Textarea({
  variant = 'default',
  ...props
}: ControlProps<ComponentProps<'textarea'>> & { variant?: 'default' | 'plain' }) {
  return <textarea data-slot="textarea" data-variant={variant} className="ui-input" {...props} />
}

export function Field({ ...props }: ControlProps<ComponentProps<'label'>>) {
  return <label data-slot="field" className="ui-field" {...props} />
}

export function Form({ ...props }: ControlProps<ComponentProps<'form'>>) {
  return <form data-slot="form" className="ui-form" {...props} />
}
