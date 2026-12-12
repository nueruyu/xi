import { createHttpXiApi } from '@xi/api-client'
import { afterEach, expect, it, vi } from 'vitest'
import { QueryClient } from '@tanstack/react-query'
import { runQueries, UnconfirmedDelivery } from '@/application/queries'

afterEach(() => vi.unstubAllGlobals())

it.each(['queue', 'follow-up'] as const)(
  'retries an uncertain %s with the original path, prompt and submission ID',
  async (target) => {
    const client = new QueryClient()
    const mutation = runQueries.sendInstruction(createHttpXiApi().runs, 's')
    const send = () =>
      client
        .getMutationCache()
        .build(client, mutation)
        .execute({
          draft: { text: 'Inspect', submissionId: 'key' },
          runId: target === 'queue' ? null : 'run/1',
          modelProfile: 'high',
        })
    const accepted =
      target === 'queue'
        ? Response.json({
            run: {
              id: 'r',
              prompt: 'Inspect',
              follow_ups: [],
              status: 'queued',
              model_profile: 'high',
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
    await expect(send()).resolves.toBeUndefined()
    expect(fetch.mock.calls[1]).toEqual(fetch.mock.calls[0])
    const [url, options] = fetch.mock.calls[1]
    expect(url).toBe(
      target === 'queue' ? '/api/sessions/s/messages' : '/api/sessions/s/runs/run%2F1/follow-ups',
    )
    expect(options.method).toBe('POST')
    expect(JSON.parse(options.body)).toEqual({
      prompt: 'Inspect',
      submission_id: 'key',
      ...(target === 'queue' ? { model_profile: 'high' } : {}),
    })
  },
)
