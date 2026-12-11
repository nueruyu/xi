// @vitest-environment jsdom

import { fireEvent, render, screen, within } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { ModelProfileSelector } from '@/presentation/sessions/model-profile-selector'
import { queryTest, testApi } from '../../query-test'

it('loads profile details on demand and can retry without changing the selection', async () => {
  const respond = vi
    .fn<(url: URL) => Response>()
    .mockReturnValueOnce(new Response(null, { status: 503 }))
    .mockImplementation(() =>
      Response.json([
        { profile: 'low', model: 'openai:fast', reasoning_effort: null },
        { profile: 'medium', model: 'openai:balanced', reasoning_effort: 'medium' },
        { profile: 'high', model: 'openai:deep', reasoning_effort: 'high' },
      ]),
    )
  const { Wrapper } = queryTest(testApi(respond))
  const onChange = vi.fn()
  render(<ModelProfileSelector value="high" onChange={onChange} disabled={false} />, {
    wrapper: Wrapper,
  })

  expect(respond).not.toHaveBeenCalled()
  fireEvent.click(screen.getByRole('button', { name: 'New run model profile details' }))
  const popup = within(await screen.findByRole('dialog', { name: 'New run model profile details' }))
  expect(await popup.findByText('Could not load model profiles.')).toBeTruthy()
  fireEvent.click(popup.getByRole('button', { name: 'Try again' }))
  expect(await popup.findByText('Reasoning effort: Provider default')).toBeTruthy()
  const rows = popup.getAllByRole('listitem')
  expect(rows).toHaveLength(3)
  expect(rows.filter((row) => row.getAttribute('aria-current') === 'true')).toEqual([rows[2]])
  expect(within(rows[2]).getByText('openai:deep')).toBeTruthy()
  expect(respond.mock.calls.map(([url]) => url.pathname)).toEqual([
    '/api/model-profiles',
    '/api/model-profiles',
  ])
  expect(onChange).not.toHaveBeenCalled()
})
