import { expect, test } from '@playwright/test'

test('sets up an environment and keeps session activity after reload', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByText('MOCK', { exact: true })).toBeVisible()
  await page.getByRole('link', { name: 'Environments' }).click()
  await page.getByLabel('Environment name').fill('Two repos')
  await page.getByLabel('GitHub repositories').fill('example/web\nexample/api')
  await page.getByRole('button', { name: 'Save environment' }).click()
  await expect(page.getByRole('button', { name: 'Two repos 2 repositories' })).toBeVisible()

  await page.getByRole('button', { name: 'New session' }).click()
  await page.getByRole('combobox', { name: 'Environment', exact: true }).selectOption({ label: 'Two repos' })
  await page.getByLabel('Session name').fill('Publish change')
  await page.getByRole('button', { name: 'Create', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Publish change' })).toBeVisible()
  await expect(page.getByText('example/api')).toBeVisible()

  await page.getByRole('textbox', { name: 'Instruction' }).fill('Make the change and open a PR')
  await page.getByLabel('Publishing permission').selectOption('pull_request')
  await page.getByRole('button', { name: 'Send instruction' }).click()
  const pr = page.getByRole('link', { name: 'Example PR (simulated)' })
  await expect(pr).toHaveAttribute('href', 'https://github.com/example/web/pull/1')
  await page.reload()
  await expect(pr).toBeVisible()
  await page.getByRole('button', { name: 'Changes' }).click()
  await expect(page.getByText('+ Sample workspace change')).toBeVisible()

  page.once('dialog', (dialog) => dialog.accept())
  await page.getByText('⋯', { exact: true }).click()
  await page.getByRole('button', { name: 'Delete session' }).click()
  await expect(page.getByRole('heading', { name: 'Pick up where you left off.' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Publish change' })).toHaveCount(0)
})
