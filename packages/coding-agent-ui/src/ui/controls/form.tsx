import type { ControlProps } from '../foundation/index.js'
import type { ComponentProps, ReactNode } from 'react'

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

export function Form({
  layout = 'default',
  ...props
}: ControlProps<ComponentProps<'form'>> & { layout?: 'default' | 'fixed-footer' }) {
  return <form data-slot="form" data-layout={layout} className="ui-form" {...props} />
}

export function FormBody({ children }: { children: ReactNode }) {
  return (
    <div data-slot="form-body" className="ui-form-body">
      {children}
    </div>
  )
}

export function FormFooter({ children, leading }: { children: ReactNode; leading?: ReactNode }) {
  return (
    <div data-slot="form-footer" className="ui-form-footer">
      {leading && <div data-slot="form-footer-leading">{leading}</div>}
      {children}
    </div>
  )
}

export function FieldMessage({ id, error }: { id: string; error?: string }) {
  return (
    <p id={id} data-slot="field-message" aria-live="polite">
      {error ?? ''}
    </p>
  )
}
