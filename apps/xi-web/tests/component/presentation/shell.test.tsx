// @vitest-environment jsdom

import { act, fireEvent, render, renderHook, screen, waitFor } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { queryKeys } from '@/application/queries'
import { useSessionCatalog } from '@/application/session'
import { useLiveHistory } from '@/application/history'
import { createBrowserInstructionComposerStore } from '@/infrastructure/instructions'
import { FindSession } from '@/presentation/shell/find-session'
import { SessionNameInput } from '@/presentation/shell/session-name-input'
import { useSessionMenu } from '@/presentation/shell/use-session-management'
import { sessionTitleLimit } from '@/domain/session'
import { toSession } from '@/application/api-mapping'
import { queryTest, testApi } from '../../query-test'
import { wireRunPage, wireSession } from '../../api-fixtures'

it('finds sessions by title and repository and ignores the global shortcut in editable fields', async () => {
  const sessions = [
    { ...wireSession, id: 'a', title: 'Session A', repositories: ['example/alpha'] },
    { ...wireSession, id: 'b', title: 'Session B', repositories: ['example/beta'] },
    { ...wireSession, id: 'c', title: 'Other', repositories: ['example/gamma'] },
  ]
  const choose = vi.fn()
  const api = testApi((url) => {
    if (url.pathname === '/api/sessions') return Response.json({ sessions })
    throw new Error('Unexpected request: ' + url)
  })
  const scroll = Object.getOwnPropertyDescriptor(Element.prototype, 'scrollIntoView')
  Object.defineProperty(Element.prototype, 'scrollIntoView', {
    configurable: true,
    value: vi.fn(),
  })
  try {
    function Search() {
      return (
        <>
          <textarea aria-label="Draft" />
          <FindSession sessions={useSessionCatalog()} onChoose={choose} />
        </>
      )
    }
    const { Wrapper } = queryTest(api)
    const view = render(<Search />, { wrapper: Wrapper })
    const trigger = screen.getByRole('button', { name: 'Find session' })
    fireEvent.keyDown(screen.getByRole('textbox', { name: 'Draft' }), {
      key: 'k',
      ctrlKey: true,
    })
    expect(screen.queryByRole('dialog')).toBeNull()
    fireEvent.keyDown(trigger, { key: 'k', ctrlKey: true })
    const input = await screen.findByRole('combobox', { name: 'Search sessions' })
    fireEvent.change(input, { target: { value: 'absent' } })
    expect(await screen.findByText('No matching sessions.')).toBeTruthy()
    fireEvent.change(input, { target: { value: 'example/gamma' } })
    expect(screen.getAllByRole('option')).toHaveLength(1)
    fireEvent.change(input, { target: { value: 'session' } })
    expect(screen.getAllByRole('option')).toHaveLength(2)
    fireEvent.keyDown(input, { key: 'ArrowDown' })
    const selected = screen.getByRole('option', { selected: true }).textContent
    fireEvent.keyDown(input, { key: 'Enter' })
    expect(choose).toHaveBeenCalledWith(selected?.includes('Session A') ? 'a' : 'b')
    view.unmount()
  } finally {
    if (scroll) Object.defineProperty(Element.prototype, 'scrollIntoView', scroll)
    else Reflect.deleteProperty(Element.prototype, 'scrollIntoView')
  }
})

it('updates the session list and open snapshot on rename without losing another session draft', async () => {
  let dto = wireSession
  const rename = vi.fn((body: { title: string }) => {
    dto = { ...dto, ...body }
    return Response.json(dto)
  })
  const api = testApi((url, init) => {
    if (url.pathname === '/api/sessions') return Response.json({ sessions: [dto] })
    if (url.pathname === '/api/sessions/s' && init?.method === 'PATCH')
      return rename(JSON.parse(String(init.body)))
    if (url.pathname === '/api/sessions/s/run-page') return Response.json(wireRunPage(dto, [], []))
    throw new Error('Unexpected request: ' + url)
  })
  api.history.streamEvents = vi.fn(() => () => {})
  const draft = createBrowserInstructionComposerStore()
  draft.setText('other', 'Unsent work')
  const { client, Wrapper } = queryTest(api)
  const { result } = renderHook(
    () => {
      const sessions = useSessionCatalog()
      const snapshot = useLiveHistory('s')
      const management = useSessionMenu(toSession(wireSession), vi.fn())
      return { sessions, snapshot, management }
    },
    { wrapper: Wrapper },
  )
  await waitFor(() => expect(result.current.snapshot.data?.session.title).toBe(wireSession.title))
  act(() => result.current.management.startRename())
  act(() => result.current.management.setTitle('Renamed session'))
  act(() => result.current.management.submitRename())
  await waitFor(() => expect(result.current.management.renaming).toBe(false))
  expect(rename).toHaveBeenCalledWith({ title: 'Renamed session' })
  expect(result.current.snapshot.data?.session.title).toBe('Renamed session')
  expect(result.current.sessions.items[0]?.title).toBe('Renamed session')
  expect(client.getQueryData(queryKeys.sessions)).toEqual(
    expect.arrayContaining([expect.objectContaining({ title: 'Renamed session' })]),
  )
  const restored = createBrowserInstructionComposerStore().getSessionStore('other').getState()
  expect(restored.draft?.text).toBe('Unsent work')
})

it('uses the session name limit in the actual form input', () => {
  render(<SessionNameInput />)
  const name = screen.getByRole<HTMLInputElement>('textbox', { name: 'Session name' })
  const valid = '\u{20bb7}'.repeat(sessionTitleLimit)
  fireEvent.change(name, { target: { value: valid } })
  expect(name.validity.patternMismatch).toBe(false)
  fireEvent.change(name, { target: { value: valid + 'a' } })
  expect(name.validity.patternMismatch).toBe(true)
})

it('tracks the system theme and persists explicit themes across remounts', async () => {
  const media = Object.assign(new EventTarget(), { matches: true })
  vi.stubGlobal(
    'matchMedia',
    vi.fn(() => media),
  )
  const { ThemeSelect } = await import('@/presentation/shell/theme')
  const root = document.documentElement
  const view = render(<ThemeSelect />)
  expect(root.dataset.theme).toBe('dark')
  act(() => {
    media.matches = false
    media.dispatchEvent(new Event('change'))
  })
  expect(root.dataset.theme).toBe('light')
  fireEvent.click(screen.getByRole('button', { name: 'Color theme: System' }))
  expect(await screen.findByRole('menuitemradio', { name: 'System' })).toBeTruthy()
  fireEvent.click(screen.getByRole('menuitemradio', { name: 'Light' }))
  await waitFor(() => expect(localStorage.getItem('xi.color-theme')).toBe('light'))
  fireEvent.click(screen.getByRole('button', { name: 'Color theme: Light' }))
  fireEvent.click(await screen.findByRole('menuitemradio', { name: 'Dark' }))
  await waitFor(() => expect(localStorage.getItem('xi.color-theme')).toBe('dark'))
  expect(root.dataset.theme).toBe('dark')
  view.unmount()
  render(<ThemeSelect />)
  expect(screen.getByRole('button', { name: 'Color theme: Dark' })).toBeTruthy()
  expect(root.dataset.theme).toBe('dark')
  delete root.dataset.theme
})
