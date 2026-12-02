import type { MessageTextPart, SessionSearchEntries } from '@/application/read-models'
import type { InstructionText, Run } from '@/domain/run'
import type { MessageRef } from '@/domain/history'

export function applyMessageText<T extends SessionSearchEntries>(
  data: T,
  values: ReadonlyMap<MessageRef, string | null>,
  part: MessageTextPart,
): T {
  function apply<T extends InstructionText>(input: T): T {
    const value = input.promptRef === undefined ? undefined : values.get(input.promptRef)
    if (value === undefined) return input
    if (part === 'characters') return { ...input, searchCharacters: value }
    return value === null ? input : { ...input, prompt: value, promptRef: undefined }
  }
  const hasInstructions = [...values.keys()].some((key) => typeof key === 'string')
  return {
    ...data,
    runs: hasInstructions
      ? data.runs.map((run) => {
          const updated = apply(run)
          return run.followUps.some((f) => f.promptRef && values.has(f.promptRef))
            ? { ...updated, followUps: run.followUps.map(apply) }
            : updated
        })
      : data.runs,
    events: data.events.map((event) => {
      const value = event.textDeferred ? values.get(event.id) : undefined
      if (value === undefined) return event
      if (part === 'characters') return { ...event, searchCharacters: value }
      return value === null ? event : { ...event, text: value, textDeferred: false }
    }),
  }
}

export function retainInstructionText(
  runs: readonly Run[],
  previous: readonly Run[],
): readonly Run[] {
  if (!runs.some((run) => run.promptRef || run.followUps.some((f) => f.promptRef))) return runs
  const known = new Map(previous.map((run) => [run.id, run]))
  function retain<T extends InstructionText>(input: T, old?: InstructionText): T {
    if (!input.promptRef || !old) return input
    if (!old.promptRef) return { ...input, prompt: old.prompt, promptRef: undefined }
    if (input.searchCharacters !== undefined || old.searchCharacters === undefined) return input
    return { ...input, searchCharacters: old.searchCharacters }
  }
  return runs.map((run) => {
    const old = known.get(run.id)
    const updated = retain(run, old)
    if (!old || !run.followUps.some((f) => f.promptRef)) return updated
    const followUps = new Map(old.followUps.map((f) => [f.id, f]))
    return { ...updated, followUps: run.followUps.map((f) => retain(f, followUps.get(f.id))) }
  })
}
