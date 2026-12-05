// @vitest-environment jsdom

import { act, fireEvent, render, renderHook, screen, waitFor } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { useRef, type ReactNode } from 'react'
import { EnvironmentDraftProvider } from '@/application/environment'
import { allowedHttpsHosts, environmentNameLimit } from '@/domain/environment'
import { browserEnvironmentDrafts } from '@/infrastructure/environments'
import { EnvironmentEditorDialog } from '@/presentation/environments/environment-editor-dialog'
import { useEnvironmentEditor } from '@/presentation/environments/use-environment-editor'
import { queryTest, testApi } from '../../query-test'
import { wireEnvironment } from '../../api-fixtures'

function editorTest() {
  let environment = wireEnvironment
  const save = vi.fn((body: object) => {
    environment = { ...environment, ...body }
    return Response.json({ environment })
  })
  const api = testApi((url, init) => {
    if (init?.method === 'PUT') return save(JSON.parse(String(init.body)))
    if (url.pathname.endsWith('/environments')) {
      return Response.json({ environments: [environment] })
    }
    throw new Error('Unexpected request: ' + url)
  })
  const { Wrapper } = queryTest(api)
  const store = browserEnvironmentDrafts()
  function Providers({ children }: { children: ReactNode }) {
    return (
      <Wrapper>
        <EnvironmentDraftProvider value={store}>{children}</EnvironmentDraftProvider>
      </Wrapper>
    )
  }
  return { Providers, store, save }
}

it('keeps separate environment edits, saves only the selected draft and restores the other', async () => {
  const { Providers, store, save } = editorTest()
  const { result, unmount } = renderHook(useEnvironmentEditor, { wrapper: Providers })
  await waitFor(() => expect(result.current.query.isSuccess).toBe(true))
  act(() => result.current.show('e'))
  const policy = '[network.allowed_https_hosts]\nadd = ["docs.example.org"]'
  act(() => result.current.edit('name', 'Unsaved name'))
  act(() => result.current.edit('environmentPolicy', policy))
  expect(allowedHttpsHosts(result.current.policy)).toContain('docs.example.org')
  act(() => result.current.changeOpen(false))
  act(() => result.current.show('new'))
  act(() => result.current.edit('name', 'Separate draft'))
  act(() => result.current.changeOpen(false))
  act(() => result.current.show('e'))
  expect(result.current.draft.name).toBe('Unsaved name')
  expect(result.current.policy).toBe(policy)
  act(() => result.current.submit())
  await waitFor(() => expect(result.current.notice).toBe('Saved Unsaved name.'))
  expect(save).toHaveBeenCalledWith(
    expect.objectContaining({ name: 'Unsaved name', environment_policy: policy }),
  )
  expect(result.current.open).toBe(false)
  expect(store.getState().drafts.e).toBeUndefined()
  expect(store.getState().drafts.new.name).toBe('Separate draft')
  unmount()

  const reloaded = editorTest()
  const editor = renderHook(useEnvironmentEditor, { wrapper: reloaded.Providers })
  act(() => editor.result.current.show('new'))
  expect(editor.result.current.draft.name).toBe('Separate draft')
  act(() => editor.result.current.discardEdits())
  expect(editor.result.current.draft.name).toBe('')
})

it('migrates an older environment draft without losing its explicit host list', () => {
  sessionStorage.setItem(
    'xi.environment-drafts',
    JSON.stringify({
      version: 0,
      state: {
        drafts: {
          new: {
            name: 'Saved draft',
            image: 'python:3.11',
            repositories: 'example/tools',
            repositoryPolicy: '[repositories."example/tools"]\nread = "deny"',
            httpsHosts: 'mirror.example.org',
          },
        },
      },
    }),
  )
  const draft = browserEnvironmentDrafts().getState().drafts.new
  expect(draft.name).toBe('Saved draft')
  expect(draft.environmentPolicy).toContain('read = "deny"')
  expect(allowedHttpsHosts(draft.environmentPolicy!)).toEqual(['mirror.example.org'])
})

it('validates environment names by Unicode code points and renders the policy preview', async () => {
  const { Providers } = editorTest()
  function Editor() {
    const editor = useEnvironmentEditor()
    const opener = useRef<HTMLButtonElement>(null)
    return (
      <>
        <button ref={opener} onClick={() => editor.show('new')}>
          New environment
        </button>
        <EnvironmentEditorDialog editor={editor} opener={opener} />
      </>
    )
  }
  render(<Editor />, { wrapper: Providers })
  fireEvent.click(screen.getByRole('button', { name: 'New environment' }))
  const name = await screen.findByRole<HTMLInputElement>('textbox', { name: 'Environment name' })
  const valid = '\u{20bb7}'.repeat(environmentNameLimit)
  fireEvent.change(name, { target: { value: valid } })
  expect(name.validity.patternMismatch).toBe(false)
  fireEvent.change(name, { target: { value: valid + 'a' } })
  expect(name.validity.patternMismatch).toBe(true)
  fireEvent.change(screen.getByLabelText('Environment policy (TOML)'), {
    target: { value: '[network.allowed_https_hosts]\nadd = ["docs.example.org"]' },
  })
  expect(screen.getByText(/VM HTTPS hosts:/).textContent).toContain('docs.example.org')
})
