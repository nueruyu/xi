import type { ComponentProps } from 'react'
import { cn } from './cn.js'

export function Input({ className, ...props }: ComponentProps<'input'>) {
  return <input data-slot="input" className={cn('ui-input', className)} {...props} />
}

export function Textarea({
  className,
  variant = 'default',
  ...props
}: ComponentProps<'textarea'> & { variant?: 'default' | 'plain' }) {
  return (
    <textarea
      data-slot="textarea"
      data-variant={variant}
      className={cn('ui-input', className)}
      {...props}
    />
  )
}

export function Field({ className, ...props }: ComponentProps<'label'>) {
  return <label data-slot="field" className={cn('ui-field', className)} {...props} />
}

export function Form({ className, ...props }: ComponentProps<'form'>) {
  return <form data-slot="form" className={cn('ui-form', className)} {...props} />
}
