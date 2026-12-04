import type { ComponentProps } from 'react'
import { Input } from './form.js'
import { cn } from './cn.js'

export function SearchInput(props: ComponentProps<typeof Input>) {
  return <Input type="search" {...props} />
}

export function SearchResultList({ className, ...props }: ComponentProps<'div'>) {
  return (
    <div data-slot="search-results" className={cn('ui-search-results', className)} {...props} />
  )
}

export function SearchResultItem({ className, ...props }: ComponentProps<'button'>) {
  return (
    <button
      data-slot="search-result"
      type="button"
      className={cn('ui-search-result', className)}
      {...props}
    />
  )
}
