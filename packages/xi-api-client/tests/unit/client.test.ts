import { afterEach, expect, it, vi } from 'vitest'
import { HttpError, createHttpXiApi } from '../../src/index.js'

afterEach(() => vi.unstubAllGlobals())

it('reads the API response without renaming or projecting its fields', async () => {
  const response = {
    session: { id: 's/1' },
    runs: [],
    events: [],
    conversation_start: { covered_run_ids: ['r1'], live_resume_cursor: 9 },
  }
  const fetch = vi.fn<typeof globalThis.fetch>().mockResolvedValue(Response.json(response))
  const api = createHttpXiApi({ baseUrl: 'https://xi.example/', fetch })

  const result = await api.history.getSession('s/1', { compact: false, limit_activity: true })

  expect(result).toEqual(response)
  expect(fetch).toHaveBeenCalledExactlyOnceWith(
    'https://xi.example/api/sessions/s%2F1?compact=false&limit_activity=true',
    expect.objectContaining({ method: 'GET' }),
  )
})

it('serializes an archived history request with repeated run IDs and a zero cursor', async () => {
  const fetch = vi
    .fn<typeof globalThis.fetch>()
    .mockResolvedValue(Response.json({ events: [], next_cursor: null }))
  const api = createHttpXiApi({ fetch })

  await expect(
    api.history.listActivity('s', { cursor: 0, run_ids: ['r/1', 'r 2'] }),
  ).resolves.toEqual({
    events: [],
    next_cursor: null,
  })
  expect(fetch).toHaveBeenCalledExactlyOnceWith(
    '/api/sessions/s/activity?cursor=0&run_ids=r%2F1&run_ids=r+2',
    expect.objectContaining({ method: 'GET' }),
  )
})

it('writes the Python request fields and accepts an empty response', async () => {
  const fetch = vi
    .fn<typeof globalThis.fetch>()
    .mockResolvedValue(new Response(null, { status: 202 }))
  const api = createHttpXiApi({ fetch })

  await expect(
    api.runs.sendFollowUp('s', 'r', { prompt: 'Check tests', submission_id: 'sub' }),
  ).resolves.toBeUndefined()
  expect(fetch).toHaveBeenCalledExactlyOnceWith('/api/sessions/s/runs/r/follow-ups', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ prompt: 'Check tests', submission_id: 'sub' }),
  })
})

it('preserves HTTP error status and validation messages from the API', async () => {
  const fetch = vi
    .fn<typeof globalThis.fetch>()
    .mockResolvedValue(
      Response.json(
        { detail: [{ loc: ['body', 'submission_id'], msg: 'Invalid value' }] },
        { status: 422 },
      ),
    )
  const api = createHttpXiApi({ fetch })

  await expect(api.runs.sendMessage('s', { prompt: 'Check tests' })).rejects.toEqual(
    new HttpError(422, 'submission id: Invalid value'),
  )
})

it('decodes each SSE event and closes the transport on unsubscribe', () => {
  const connections: FakeEventSource[] = []
  class FakeEventSource extends EventTarget {
    static readonly CLOSED = 2
    readyState = 1
    onopen?: () => void
    onerror?: () => void
    readonly close = vi.fn()

    constructor(readonly url: string) {
      super()
      connections.push(this)
    }
  }
  vi.stubGlobal('EventSource', FakeEventSource)
  const api = createHttpXiApi()
  const handlers = {
    onActivity: vi.fn(),
    onGenerationPreview: vi.fn(),
    onSummaryUpdated: vi.fn(),
    onReplayEnd: vi.fn(),
    onOpen: vi.fn(),
    onError: vi.fn(),
  }

  const close = api.history.streamEvents('s/1', { cursor: 8, through: 12 }, handlers)
  const [source] = connections
  expect(source.url).toBe('/api/sessions/s%2F1/events?cursor=8&through=12')
  source.onopen?.()
  const event = {
    id: 9,
    run_id: 'r1',
    kind: 'text',
    text: 'Answer',
    detail: null,
    repository: null,
  }
  const preview = {
    run_id: 'r1',
    text: 'Inspect the workspace.',
    tool_name: null,
    kind: 'reasoning',
  }
  source.dispatchEvent(new MessageEvent('activity', { data: JSON.stringify(event) }))
  source.dispatchEvent(new MessageEvent('generation_preview', { data: JSON.stringify(preview) }))
  source.dispatchEvent(new MessageEvent('generation_preview', { data: 'null' }))
  source.dispatchEvent(new MessageEvent('summary_updated', { data: '"r1"' }))
  source.dispatchEvent(new MessageEvent('summary_updated', { data: 'null' }))
  source.dispatchEvent(new MessageEvent('replay_end', { data: '12' }))
  source.readyState = FakeEventSource.CLOSED
  source.onerror?.()
  close()

  expect(handlers.onOpen).toHaveBeenCalledOnce()
  expect(handlers.onActivity).toHaveBeenCalledExactlyOnceWith(event)
  expect(handlers.onGenerationPreview.mock.calls).toEqual([[preview], [null]])
  expect(handlers.onSummaryUpdated.mock.calls).toEqual([['r1'], [null]])
  expect(handlers.onReplayEnd).toHaveBeenCalledExactlyOnceWith(12)
  expect(handlers.onError).toHaveBeenCalledExactlyOnceWith(true)
  expect(source.close).toHaveBeenCalledOnce()
  expect(connections).toHaveLength(1)
})
