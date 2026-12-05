import { Input, Field } from 'coding-agent-ui'
import { sessionTitleLimit } from '@/domain/session'
import { codePointLimitPattern } from '@/lib/text-length'
import type { ComponentProps } from 'react'

export function SessionNameInput(props: ComponentProps<typeof Input>) {
  return (
    <Field>
      Session name
      <Input
        name="title"
        pattern={codePointLimitPattern(sessionTitleLimit)}
        title={`Use up to ${sessionTitleLimit} characters.`}
        {...props}
      />
    </Field>
  )
}
