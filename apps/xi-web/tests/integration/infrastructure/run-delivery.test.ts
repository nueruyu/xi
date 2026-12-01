import { XiApiClient } from '@xi/api-client'
import { afterEach, expect, it, vi } from 'vitest'
import { HttpRunGateway } from '@/infrastructure/session-api'
import { UnconfirmedDelivery } from '@/application/run'

afterEach(() => vi.unstubAllGlobals())

it.each(['queue', 'follow-up'] as const)(
  'retries an uncertain %s with the original path, prompt and submission ID',
  async (target) => {
    const gateway = new HttpRunGateway(new XiApiClient())
    const send =
      target === 'queue'
        ? () => gateway.sendMessage('s', 'Inspect', 'key')
        : () => gateway.sendFollowUp('s', 'run/1', 'Inspect', 'key')
    const accepted =
      target === 'queue'
        ? Response.json({
            run: {
              id: 'r',
              prompt: 'Inspect',
              follow_ups: [],
              status: 'queued',
              created_at: 'today',
            },
          })
        : new Response(null, { status: 202 })
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(new Response(null, { status: 504 }))
      .mockResolvedValueOnce(accepted)
    vi.stubGlobal('fetch', fetch)
    await expect(send()).rejects.toBeInstanceOf(UnconfirmedDelivery)
    const response = await send()
    if (target === 'queue') expect(response).toMatchObject({ id: 'r', status: 'queued' })
    else expect(response).toBeUndefined()
    expect(fetch.mock.calls[1]).toEqual(fetch.mock.calls[0])
    const [url, options] = fetch.mock.calls[1]
    expect(url).toBe(
      target === 'queue' ? '/api/sessions/s/messages' : '/api/sessions/s/runs/run%2F1/follow-ups',
    )
    expect(options.method).toBe('POST')
    expect(JSON.parse(options.body)).toEqual({ prompt: 'Inspect', submission_id: 'key' })
  },
)
