import { expect, test } from '@playwright/test'

test('marks the generated fallback in the sidebar and header, but not the placeholder', async ({
  page,
}) => {
  const session = {
    title: null,
    environmentId: 'preview',
    environmentName: 'Example workspace',
    repositories: ['example/xi'],
    createdAt: '2026-01-01T00:00:00Z',
    deleting: false,
  }
  await page.addInitScript(
    (sessions) => {
      localStorage.setItem('xi.mock.sessions', JSON.stringify(sessions))
    },
    [
      {
        session: { ...session, id: 'generated' },
        summary: { title: 'Parser migration', content: '' },
        runs: [],
        events: [],
      },
      { session: { ...session, id: 'untitled' }, runs: [], events: [] },
    ],
  )
  await page.goto('/sessions/generated')

  const label = 'Automatically generated title'
  const navigation = page.getByRole('navigation', { name: 'Sessions' })
  const generated = navigation.getByRole('link', { name: 'Parser migration' })
  const untitled = navigation.getByRole('link', { name: 'New session' })
  const main = page.getByRole('main')
  await expect(main.getByRole('heading', { name: 'Parser migration' })).toBeVisible()
  await expect(main.getByRole('img', { name: label })).toBeVisible()
  await generated.getByRole('img', { name: label }).hover()
  await expect(page.getByRole('tooltip')).toHaveText(label)
  await expect(untitled.getByRole('img', { name: label })).toHaveCount(0)

  await untitled.click()
  await expect(main.getByRole('heading', { name: 'New session' })).toBeVisible()
  await expect(main.getByRole('img', { name: label })).toHaveCount(0)
})
