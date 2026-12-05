import { expect, test } from '@playwright/test'

test('preserves the composer focus cue with reduced motion and forced colors', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'dark', reducedMotion: 'no-preference' })
  await page.goto('/')
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  const header = page.locator('[data-slot="topbar"]')
  const headerAnimation = () =>
    header.evaluate((element) => getComputedStyle(element, '::after').animationName)
  await expect.poll(headerAnimation).toBe('agent-header-spectrum')

  await page.getByRole('button', { name: 'New session' }).click()
  await page.getByRole('combobox', { name: 'Environment', exact: true }).click()
  await page.getByRole('option', { name: 'Example workspace', exact: true }).click()
  await page.getByLabel('Session name').fill('Appearance')
  await page.getByRole('button', { name: 'Create session', exact: true }).click()

  const input = page.getByRole('textbox', { name: 'Instruction' })
  const composer = page.locator('.composer')
  await input.focus()
  await expect(input).toBeFocused()
  await expect(composer).toHaveCSS('background-image', /conic-gradient/)
  await expect(composer).toHaveCSS('animation-name', 'agent-composer-focus')
  await input.blur()
  await expect(composer).toHaveCSS('background-image', 'none')

  await page.emulateMedia({ colorScheme: 'light', reducedMotion: 'reduce' })
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')
  await expect.poll(headerAnimation).toBe('none')
  await input.focus()
  await expect(composer).toHaveCSS('background-image', /conic-gradient/)
  await expect(composer).toHaveCSS('animation-name', 'none')

  await page.emulateMedia({ forcedColors: 'active' })
  await expect(input).toBeFocused()
  await expect(composer).toHaveCSS('background-image', 'none')
  await expect(composer).toHaveCSS('outline-style', 'solid')
  await expect(composer).toHaveCSS('outline-width', '2px')
})
