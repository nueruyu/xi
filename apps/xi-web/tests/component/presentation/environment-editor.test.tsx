// @vitest-environment jsdom

import { act, fireEvent, render, renderHook, screen, waitFor, within } from '@testing-library/react'
import { createMockXiApi } from '@xi/api-client/mock'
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
  const mock = createMockXiApi()
  const api = testApi(async (url, init) => {
    if (url.pathname.endsWith('/config/preview')) {
      return Response.json(
        await mock.environmentConfig.previewEnvironmentConfig(JSON.parse(String(init?.body))),
      )
    }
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
  await waitFor(() => expect(result.current.catalog.loaded).toBe(true))
  act(() => result.current.show('e'))
  expect(result.current.advancedOpen).toBe(false)
  act(() => result.current.setAdvancedOpen(true))
  act(() => result.current.changeOpen(false))
  act(() => result.current.show('e'))
  expect(result.current.advancedOpen).toBe(false)
  await waitFor(() => expect(result.current.config.valid).toBe(true))
  expect(result.current.canSave).toBe(false)
  act(() => result.current.edit('name', 'Updated'))
  expect(result.current.canSave).toBe(true)
  act(() => result.current.edit('name', wireEnvironment.name))
  expect(result.current.canSave).toBe(false)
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
  await waitFor(() => expect(result.current.canSave).toBe(true))
  await act(() => result.current.submit())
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
  act(() => editor.result.current.changeOpen(false))
  act(() => editor.result.current.show('new'))
  expect(editor.result.current.draft.name).toBe('Separate draft')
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

it('validates environment names and edits configuration through the GUI', async () => {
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
  const dialog = await screen.findByRole('dialog', { name: 'New environment' })
  const disclosure = within(dialog).getByText('Access settings').closest('details')
  expect(disclosure?.open).toBe(false)
  const repositories = within(dialog).getByLabelText('GitHub repositories')
  fireEvent.change(repositories, { target: { value: 'invalid' } })
  expect(repositories.getAttribute('aria-invalid')).toBe('true')
  expect(within(dialog).getByText('Use owner/repository or a GitHub HTTPS URL.')).toBeTruthy()
  fireEvent.change(repositories, { target: { value: 'example/web' } })
  expect(repositories.getAttribute('aria-invalid')).toBe('false')
  fireEvent.change(name, { target: { value: 'New environment' } })
  fireEvent.click(within(dialog).getByText('Access settings'))
  const hosts = await within(dialog).findByLabelText('Add HTTPS hosts')
  await waitFor(() => expect(hosts.hasAttribute('disabled')).toBe(false))
  fireEvent.change(hosts, { target: { value: 'docs.example.org' } })
  fireEvent.click(within(dialog).getByRole('button', { name: 'Add sandbox hosts' }))
  const host = await within(dialog).findByRole('switch', { name: 'Allow docs.example.org' })
  expect(host.getAttribute('aria-checked')).toBe('true')
  fireEvent.click(within(dialog).getByRole('tab', { name: 'Effective' }))
  const effective = await within(dialog).findByRole('tabpanel', { name: 'Effective' })
  expect(within(effective).getByText('docs.example.org', { exact: true })).toBeTruthy()
  expect(within(effective).queryByRole('switch')).toBeNull()
  expect(
    within(effective)
      .getByText('docs.example.org', { exact: true })
      .closest('[data-slot="setting-row"]')
      ?.getAttribute('data-highlighted'),
  ).toBe('true')
})
