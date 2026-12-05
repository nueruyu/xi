import type { ReactNode } from 'react'
import { UserMessage } from 'coding-agent-ui'
import type { MessageRef } from '@/domain/history'
import type { InstructionText } from '@/domain/run'

export function InstructionMessage({
  input,
  id,
  label,
  copyLabel,
  request,
  followUp = false,
  children,
}: {
  input: InstructionText
  id: string
  label: ReactNode
  copyLabel: string
  request: (id: MessageRef) => void
  followUp?: boolean
  children?: ReactNode
}) {
  const ref = input.promptRef
  return (
    <UserMessage
      id={id}
      label={label}
      text={input.prompt}
      deferredId={ref}
      load={ref ? () => request(ref) : undefined}
      copyLabel={copyLabel}
      followUp={followUp}
    >
      {children}
    </UserMessage>
  )
}
