import type { ReactNode } from 'react'
import { CopyButton, MessageMarkdown } from 'coding-agent-ui'
import type { MessageRef } from '@/domain/history'
import type { InstructionText } from '@/domain/run'
import { DeferredMessage } from './deferred-message'

function InstructionBody({
  input,
  copyLabel,
  request,
}: {
  input: InstructionText
  copyLabel: string
  request: (id: MessageRef) => void
}) {
  if (!input.promptRef)
    return (
      <>
        <CopyButton label={copyLabel} text={input.prompt} />
        <MessageMarkdown text={input.prompt} />
      </>
    )
  const ref = input.promptRef
  return (
    <>
      <p className="quiet">{input.prompt}…</p>
      <DeferredMessage label="Load full instruction" load={() => request(ref)} />
    </>
  )
}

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
  return (
    <div
      id={id}
      tabIndex={-1}
      className={followUp ? 'user-message follow-up copy-group' : 'user-message copy-group'}
      data-deferred-instruction={input.promptRef}
    >
      <span>{label}</span>
      <InstructionBody input={input} copyLabel={copyLabel} request={request} />
      {children}
    </div>
  )
}
