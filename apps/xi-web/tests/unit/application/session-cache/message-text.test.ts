import { expect, it } from 'vitest'
import { applyMessageText, retainInstructionText } from '@/application/session-cache/message-text'
import type { SessionSnapshot } from '@/application/read-models'
import type { MessageRef } from '@/domain/history'

it('keeps instruction IDs separate from numeric event IDs and retains text across refresh', () => {
  const snapshot: SessionSnapshot = {
    session: {
      id: 's',
      title: 'Test',
      storedTitle: 'Test',
      summaryTitle: null,
      environmentId: 'e',
      environmentName: 'Env',
      repositories: [],
      createdAt: '',
      deleting: false,
    },
    runs: [
      {
        id: 'r',
        status: 'completed',
        modelProfile: 'high',
        prompt: 'Partial',
        promptRef: '7',
        createdAt: '',
        followUps: [{ id: 'f', prompt: 'Short', promptRef: 'f', delivered: false }],
      },
    ],
    events: [
      {
        id: 7,
        runId: 'r',
        kind: 'completed',
        text: '',
        textDeferred: true,
        detail: null,
        repository: null,
      },
    ],
  }
  const indexed = applyMessageText(snapshot, new Map([['f', 'abc']]), 'characters')
  const restored = applyMessageText(
    indexed,
    new Map<MessageRef, string>([
      [7, 'Full answer'],
      ['7', 'Full instruction'],
    ]),
    'body',
  )
  expect(restored.events[0].text).toBe('Full answer')
  expect(restored.runs[0].prompt).toBe('Full instruction')
  const changed = [
    { ...snapshot.runs[0], followUps: [{ ...snapshot.runs[0].followUps[0], delivered: true }] },
  ]
  const refreshed = retainInstructionText(changed, restored.runs)
  expect(refreshed[0].promptRef).toBeUndefined()
  expect(refreshed[0].prompt).toBe('Full instruction')
  expect(refreshed[0].followUps[0]).toMatchObject({
    delivered: true,
    promptRef: 'f',
    searchCharacters: 'abc',
  })
})
