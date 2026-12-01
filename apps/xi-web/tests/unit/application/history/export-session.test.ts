import { expect, it, vi } from 'vitest'
import type { SessionHistoryGateway } from '@/application/ports'
import { exportSession } from '@/application/history'
import { activity, run, session } from '../../../session-fixtures'

it('keeps interleaved tool outcomes and follow-ups in the order recorded', async () => {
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
  const readFullSessionHistory = vi
    .fn<SessionHistoryGateway['readFullSessionHistory']>()
    .mockResolvedValue({
      scope: 'full',
      session,
      runs: [
        {
          ...run('r', 'completed'),
          followUps: [{ id: 'f', prompt: 'Follow-up prompt', delivered: true }],
        },
      ],
      events,
    })
  const { filename, markdown } = await exportSession({ readFullSessionHistory }, session.id)
  expect(readFullSessionHistory).toHaveBeenCalledExactlyOnceWith(session.id)
  expect(filename).toBe(`xi-session-${session.id}.md`)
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

it('renders shell output and repository patches as literal blocks in the export', async () => {
  const ticks = '```'
  const readFullSessionHistory = vi
    .fn<SessionHistoryGateway['readFullSessionHistory']>()
    .mockResolvedValue({
      scope: 'full',
      session,
      runs: [{ ...run('r', 'completed'), prompt: 'Run tests' }],
      events: [
        {
          ...activity(1, 'tool_result'),
          text: 'shell',
          toolCallId: 'shell-1',
          detail: JSON.stringify({
            exit_code: 2,
            stdout: ticks + '\n[Output truncated]',
            stderr: '',
          }),
        },
        { ...activity(2, 'diff'), repository: 'example/xi', text: '+changed' },
      ],
    })

  const { markdown } = await exportSession({ readFullSessionHistory }, session.id)
  expect(markdown).toBe(`# Session

- Session: s
- Created: today
- Environment: Tools
- Repository: example/xi

## Run 1 · completed

r · today

### User

Run tests

### Tool result · shell

Call: shell-1

Exit code: 2

**stdout**

${ticks + '`'}
${ticks}
[Output truncated]
${ticks + '`'}

**stderr**

${ticks}

${ticks}

### Diff

Repository: example/xi

${ticks}
+changed
${ticks}
`)
})
