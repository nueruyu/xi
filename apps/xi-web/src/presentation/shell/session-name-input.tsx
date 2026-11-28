import { sessionTitleLimit } from '@/domain/session'
import { codePointLimitPattern } from '@/lib/text-length'
import type { ComponentProps } from 'react'

export function SessionNameInput(props: ComponentProps<'input'>) {
  return (
    <label>
      Session name
      <input
        name="title"
        pattern={codePointLimitPattern(sessionTitleLimit)}
        title={`Use up to ${sessionTitleLimit} characters.`}
        {...props}
      />
    </label>
  )
}
