import { expect, it } from 'vitest'
import { sessionMarkdown } from '@/presentation/sessions/session-markdown'
import { activity, run, session } from '../../../session-fixtures'

it('keeps interleaved tool outcomes and follow-ups in the order recorded', () => {
  const events = [
    { ...activity(1, 'tool_call'), text: 'patch', detail: 'old argument format', toolCallId: 'a' },
    { ...activity(2, 'tool_call'), text: 'patch', detail: null, toolCallId: 'b' },
    { ...activity(3, 'follow_up_accepted'), detail: 'f' },
    { ...activity(4, 'tool_error'), text: 'patch', detail: 'conflict', toolCallId: 'b' },
    {
      ...activity(5, 'tool_cancelled'),
      text: 'patch',
      detail: 'cancelled by user',
      toolCallId: 'a',
    },
    { ...activity(6, 'tool_interrupted'), text: 'shell', detail: 'connection lost' },
    {
      ...activity(7, 'tool_rejected'),
      text: 'unknown',
      detail: JSON.stringify({ arguments: '{}', response: 'unknown tool' }),
    },
    { ...activity(8, 'text'), text: 'Final answer' },
    { ...activity(9, 'completed'), text: 'Final answer' },
  ]
  const markdown = sessionMarkdown({
    session,
    runs: [
      {
        ...run('r', 'completed'),
        followUps: [{ id: 'f', prompt: 'Follow-up prompt', delivered: true }],
      },
    ],
    events,
  })
  const passages = [
    'old argument format',
    'Call: b',
    'Follow-up prompt',
    'conflict',
    'cancelled by user',
    'connection lost',
    'unknown tool',
    'Final answer',
  ]
  let after = 0
  for (const passage of passages) {
    const index = markdown.indexOf(passage, after)
    expect(index).toBeGreaterThanOrEqual(after)
    after = index + passage.length
  }
  expect(markdown.match(/Final answer/g)).toHaveLength(1)
})
