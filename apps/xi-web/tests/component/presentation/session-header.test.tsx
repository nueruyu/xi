// @vitest-environment jsdom

import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { toSession } from '@/application/api-mapping'
import { useSessionCatalog } from '@/application/session'
import { SessionHeader } from '@/presentation/sessions/session-header'
import { ToolbarContext } from '@/presentation/shell/workspace-toolbar'
import { wireSession } from '../../api-fixtures'
import { queryTest, testApi } from '../../query-test'

vi.hoisted(() => vi.stubGlobal('matchMedia', () => ({ matches: false })))

it('falls back to the summary title without storing it', () => {
  expect(toSession({ ...wireSession, title: null }).title).toBe('New session')
  expect(toSession({ ...wireSession, title: null, summary_title: 'Parser' })).toMatchObject({
    title: 'Parser',
    storedTitle: null,
  })
})

it('keeps the saved name until the user applies the visible suggestion', async () => {
  let dto = { ...wireSession, title: 'My workspace', summary_title: 'Parser migration' }
  const rename = vi.fn((body: { title: string }) => {
    dto = { ...dto, ...body }
    return Response.json(dto)
  })
  const api = testApi((url, init) => {
    if (url.pathname === '/api/sessions') return Response.json({ sessions: [dto] })
    if (url.pathname === '/api/sessions/s' && init?.method === 'PATCH')
      return rename(JSON.parse(String(init.body)))
    throw new Error('Unexpected request: ' + url)
  })
  const toolbar = document.createElement('div')
  document.body.append(toolbar)
  const { Wrapper } = queryTest(api)

  function Header() {
    const session = useSessionCatalog().items[0]
    return (
      <ToolbarContext.Provider value={toolbar}>
        {session && <SessionHeader session={session}>{null}</SessionHeader>}
      </ToolbarContext.Provider>
    )
  }

  try {
    render(<Header />, { wrapper: Wrapper })
    const apply = await screen.findByRole('button', { name: 'Use suggested title' })
    expect(screen.getByRole('heading', { name: 'My workspace' })).toBeTruthy()
    expect(screen.getByText('Parser migration')).toBeTruthy()
    expect(screen.getByRole('img', { name: 'Automatically generated title' })).toBeTruthy()
    expect(rename).not.toHaveBeenCalled()
    fireEvent.click(apply)
    await waitFor(() =>
      expect(screen.getByRole('heading', { name: 'Parser migration' })).toBeTruthy(),
    )
    expect(rename).toHaveBeenCalledWith({ title: 'Parser migration' })
    expect(screen.queryByRole('button', { name: 'Use suggested title' })).toBeNull()
    expect(screen.queryByRole('img', { name: 'Automatically generated title' })).toBeNull()
  } finally {
    toolbar.remove()
  }
})
