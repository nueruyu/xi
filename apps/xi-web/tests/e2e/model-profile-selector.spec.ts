import { expect, test } from '@playwright/test'

test.use({ viewport: { width: 390, height: 720 }, hasTouch: true })

test('opens model profile details with a keyboard or touch without sending the draft', async ({
  page,
}) => {
  await page.goto('/')
  await page.getByRole('button', { name: 'Toggle sessions sidebar' }).tap()
  await page.getByRole('button', { name: 'New session' }).tap()
  await page.getByRole('combobox', { name: 'Environment', exact: true }).click()
  await page.getByRole('option', { name: 'Example workspace', exact: true }).click()
  await page.getByLabel('Session name').fill('Model profiles')
  await page.getByRole('button', { name: 'Create session', exact: true }).click()

  const draft = page.getByRole('textbox', { name: 'Instruction' })
  const selector = page.getByRole('combobox', { name: 'New run model profile', exact: true })
  await expect(selector.getByText('Medium', { exact: true })).toBeVisible()
  await selector.press('Tab')
  const info = page.getByRole('button', { name: 'New run model profile details' })
  await expect(info).toBeFocused()
  await page.keyboard.press('Enter')
  const popup = page.getByRole('dialog', { name: 'New run model profile details' })
  await expect(popup.locator('[aria-current="true"]')).toContainText('mock:balanced')
  await expect(popup).toBeInViewport({ ratio: 1 })
  await page.keyboard.press('Escape')
  await expect(popup).toBeHidden()
  await expect(info).toBeFocused()

  await selector.tap()
  await page.getByRole('option', { name: 'High', exact: true }).tap()
  await draft.fill('Keep this draft')
  await page.reload({ waitUntil: 'commit' })
  await expect(selector.getByText('High', { exact: true })).toBeVisible()
  await info.tap()
  await expect(popup.locator('[aria-current="true"]')).toContainText('mock:deep')
  await expect(draft).toHaveValue('Keep this draft')
})
