import { composerLabels } from './composer-labels'
import type { ReactNode, RefObject } from 'react'
import { instructionLimit } from '@/domain/run'
import { useInstructionComposer } from '@/application/run'
import {
  Composer,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from 'coding-agent-ui'

const profileOptions = [
  { value: 'low', label: 'Low' },
  { value: 'medium', label: 'Medium' },
  { value: 'high', label: 'High' },
] as const

export function SessionComposer({
  sessionId,
  context,
  currentRunId,
  stopping,
  deleting,
  onSent,
  input,
  active,
  waiting,
}: {
  context: ReactNode
  sessionId: string
  currentRunId?: string
  stopping: boolean
  deleting: boolean
  onSent: () => void
  input: RefObject<HTMLTextAreaElement | null>
  active: boolean
  waiting: boolean
}) {
  const {
    text,
    setText,
    submit,
    modelProfile,
    setModelProfile,
    canSend,
    canAddToCurrent,
    sending,
    retrying,
    overLimit,
    retryIsFollowUp,
    error,
  } = useInstructionComposer(
    sessionId,
    currentRunId ? { id: currentRunId } : undefined,
    stopping,
    deleting,
    onSent,
  )
  const { shortcut, submitLabel, hint } = composerLabels({
    retrying,
    retryIsFollowUp,
    canAddToCurrent,
    active,
    waiting,
  })

  const iconOnly = !canAddToCurrent && !active && !retrying && !sending
  const buttonLabel = sending ? 'Sending…' : submitLabel

  return (
    <Composer
      value={text}
      onChange={setText}
      onSubmit={() => submit(false)}
      onFollowUp={canAddToCurrent ? () => submit(true) : undefined}
      submitLabel={submitLabel}
      buttonLabel={buttonLabel}
      shortcut={shortcut}
      hint={hint}
      input={input}
      disabled={deleting}
      invalid={overLimit}
      canSubmit={canSend}
      iconOnly={iconOnly}
      context={context}
      options={
        <Select
          items={[...profileOptions]}
          value={modelProfile}
          onValueChange={(profile) => {
            if (profile !== null) setModelProfile(profile)
          }}
          disabled={deleting || sending || retrying}
        >
          <SelectTrigger aria-label="New run model profile" size="sm">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {profileOptions.map(({ value, label }) => (
              <SelectItem key={value} value={value}>
                {label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      }
      error={error}
      validationMessage={
        overLimit
          ? `Instructions can contain up to ${instructionLimit.toLocaleString('en-US')} characters. Your text has been kept.`
          : undefined
      }
      placeholder="Give xi an instruction…"
    />
  )
}
