import { expect, it } from 'vitest'
import { searchMessages } from '@/application/conversation-search/conversation-search'

const message = (text: string) => ({
  text,
  target: { kind: 'event' as const, runId: 'r', eventId: 1 },
  runIndex: 0,
  speaker: 'xi',
})

it('skips parsing a nonmatching ASCII message and still finds matches split by markup', () => {
  const cache = new Map<string, string>()
  const messages = [
    message('Review the **configuration**'),
    message('The **XML** [format](./format)'),
  ]
  expect(searchMessages(messages, 'xml format', 30, cache)).toHaveLength(1)
  expect([...cache.keys()]).toEqual([messages[1].text])
  expect(searchMessages(messages, 'configuration', 30, cache)).toHaveLength(1)
})

it('searches decoded characters, generated image labels, and Unicode case folds', () => {
  for (const [text, query] of [
    ['**p**&#109;', 'pm'],
    ['![](x)', 'image'],
    ['The **\u212a**it', 'kit'],
    ['A **-**-', '--'],
  ]) {
    expect(searchMessages([message(text)], query, 30, new Map()), text).toHaveLength(1)
  }
})
