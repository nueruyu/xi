const send = {
  shortcut: 'Send',
  submitLabel: 'Send instruction',
  hint: 'xi asks before writing to GitHub.',
}
const queue = {
  shortcut: 'Queue',
  submitLabel: 'Queue next run',
  hint: 'Queued runs start after the current run ends.',
}
const followUp = {
  shortcut: 'Add to current run',
  submitLabel: queue.submitLabel,
  hint: 'Live instructions go to the current run at the next model call.',
}
const retry = { shortcut: 'Retry delivery', submitLabel: 'Retry delivery' }

export function composerLabels(state: {
  active: boolean
  waiting: boolean
  canAddToCurrent: boolean
  retrying: boolean
  retryIsFollowUp: boolean
}) {
  if (state.retrying)
    return {
      ...retry,
      hint: state.retryIsFollowUp
        ? 'Retry uses the original follow-up and run.'
        : 'Retry uses the original queued instruction.',
    }
  if (state.canAddToCurrent && state.waiting)
    return {
      ...followUp,
      hint: 'The run is paused for approval. Live instructions wait until it resumes.',
    }
  if (state.canAddToCurrent) return followUp
  return state.active ? queue : send
}
