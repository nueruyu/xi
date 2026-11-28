import type { ComponentProps } from 'react'

export function SessionNameInput(props: ComponentProps<'input'>) {
  return (
    <label>
      Session name
      <input name="title" pattern="[\s\S]{0,200}" title="Use up to 200 characters." {...props} />
    </label>
  )
}
