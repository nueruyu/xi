import type { ControlProps } from '../foundation/index.js'
import type { ComponentProps } from 'react'

export function SearchResultList({ ...props }: ControlProps<ComponentProps<'div'>>) {
  return <div data-slot="search-results" className="ui-search-results" {...props} />
}

export function SearchResultItem({ ...props }: ControlProps<ComponentProps<'button'>>) {
  return <button data-slot="search-result" type="button" className="ui-search-result" {...props} />
}
