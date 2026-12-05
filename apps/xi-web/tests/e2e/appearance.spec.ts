import { expect, test } from '@playwright/test'

test('keeps the spectrum moving while preserving forced-color focus', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'dark', reducedMotion: 'reduce' })
  await page.goto('/')
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  const header = page.locator('[data-slot="topbar"]')
  const headerStyle = (property: string) =>
    header.evaluate(
      (element, name) => getComputedStyle(element, '::after').getPropertyValue(name),
      property,
    )
  await expect.poll(() => headerStyle('background-image')).toMatch(/repeating-linear-gradient/)
  await expect.poll(() => headerStyle('animation-name')).toBe('agent-spectrum-flow')
  await expect.poll(() => headerStyle('height')).toBe('1px')
  await expect.poll(() => headerStyle('animation-iteration-count')).toBe('infinite')
  await expect.poll(() => headerStyle('animation-duration')).toBe('10s')
  const headerPosition = await headerStyle('background-position')
  await expect.poll(() => headerStyle('background-position')).not.toBe(headerPosition)

  await page.getByRole('button', { name: 'New session' }).click()
  await page.getByRole('combobox', { name: 'Environment', exact: true }).click()
  await page.getByRole('option', { name: 'Example workspace', exact: true }).click()
  await page.getByLabel('Session name').fill('Appearance')
  await page.getByRole('button', { name: 'Create session', exact: true }).click()

  const input = page.getByRole('textbox', { name: 'Instruction' })
  const composer = page.locator('.composer')
  const composerStyle = (property: string) =>
    composer.evaluate(
      (element, name) => getComputedStyle(element, '::after').getPropertyValue(name),
      property,
    )
  const composerAngle = () => composerStyle('--composer-focus-angle')
  await input.blur()
  await expect.poll(() => composerStyle('opacity')).toBe('0')
  await expect.poll(() => composerStyle('animation-play-state')).toBe('paused')
  const idleBounds = await composer.boundingBox()
  await expect
    .poll(() =>
      composer.evaluate((element) => {
        const style = getComputedStyle(element)
        return style.borderTopColor !== style.borderBottomColor
      }),
    )
    .toBe(true)
  await input.focus()
  await expect(input).toBeFocused()
  await expect.poll(() => composerStyle('background-image')).toMatch(/conic-gradient/)
  await expect.poll(() => composerStyle('animation-name')).toBe('agent-spectrum-rotate')
  await expect.poll(() => composerStyle('animation-play-state')).toBe('running')
  await expect.poll(() => composerStyle('animation-iteration-count')).toBe('infinite')
  await expect.poll(() => composerStyle('animation-duration')).toBe('12s')
  await expect.poll(() => composerStyle('transition-duration')).toBe('0.16s')
  await expect.poll(() => composerStyle('opacity')).toBe('1')
  await expect(composer).toHaveCSS('border-top-width', '1px')
  expect(await composer.boundingBox()).toEqual(idleBounds)
  const angle = await composerAngle()
  await expect.poll(composerAngle).not.toBe(angle)
  await input.blur()
  await expect.poll(() => composerStyle('opacity')).toBe('0')
  await expect.poll(() => composerStyle('animation-play-state')).toBe('paused')

  await page.emulateMedia({ colorScheme: 'light', reducedMotion: 'no-preference' })
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')
  await expect.poll(() => headerStyle('animation-name')).toBe('agent-spectrum-flow')
  await input.focus()
  await expect.poll(() => composerStyle('background-image')).toMatch(/conic-gradient/)
  await expect.poll(() => composerStyle('animation-play-state')).toBe('running')
  await expect.poll(() => composerStyle('opacity')).toBe('1')

  await page.emulateMedia({ forcedColors: 'active' })
  await expect(input).toBeFocused()
  await expect.poll(() => headerStyle('display')).toBe('none')
  await expect.poll(() => composerStyle('content')).toBe('none')
  await expect(composer).toHaveCSS('outline-style', 'solid')
  await expect(composer).toHaveCSS('outline-width', '2px')
})

test('shares smooth gradient edges across buttons and resource items', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'dark' })
  await page.goto('/')
  const button = page.getByRole('button', { name: 'New session' })
  await button.blur()
  await expect(button).toBeVisible()
  const edgeColors = () =>
    button.evaluate((element) => {
      const style = getComputedStyle(element)
      return [
        style.getPropertyValue('--ui-surface-edge-top'),
        style.getPropertyValue('--ui-surface-edge-bottom'),
      ]
    })
  await expect(button).toHaveCSS('background-image', /linear-gradient.*linear-gradient/)
  await expect(button).toHaveCSS('background-clip', 'padding-box, border-box')
  await expect(button).toHaveCSS('border-top-width', '1px')
  await expect.poll(async () => new Set(await edgeColors()).size).toBe(2)
  await expect(button).toHaveCSS('box-shadow', 'none')
  await button.hover()
  const bounds = await button.boundingBox()
  await page.mouse.down()
  await expect.poll(async () => new Set(await edgeColors()).size).toBe(1)
  await expect(button).toHaveCSS('translate', 'none')
  await expect(button).toHaveCSS('scale', 'none')
  await expect(button).toHaveCSS('transform', 'none')
  expect(await button.boundingBox()).toEqual(bounds)
  await page.mouse.up()
  await page.keyboard.press('Escape')

  await page.getByRole('link', { name: 'Environments' }).click()
  for (const surface of [
    page.getByRole('button', { name: 'New environment' }),
    page.locator('[data-slot="environment-list"] > button').first(),
  ]) {
    await expect(surface).toBeVisible()
    await expect(surface).toHaveCSS('background-image', /linear-gradient.*linear-gradient/)
    await expect(surface).toHaveCSS('background-clip', 'padding-box, border-box')
    await expect(surface).toHaveCSS('border-top-width', '1px')
    await expect(surface).toHaveCSS('box-shadow', 'none')
  }
})

test('uses single field borders and a detached select popup', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'dark' })
  await page.goto('/')
  await page.getByRole('button', { name: 'New session' }).press('Enter')
  const name = page.getByRole('textbox', { name: 'Session name' })
  await expect(name).toBeFocused()
  await expect(name).toHaveCSS('outline-style', 'none')
  await expect(name).toHaveCSS('box-shadow', 'none')
  await expect(name).toHaveCSS('border-top-width', '1px')

  const select = page.getByRole('combobox', { name: 'Environment', exact: true })
  await name.press('Tab')
  await expect(select).toBeFocused()
  await expect(select).toHaveCSS('outline-style', 'none')
  await expect(select).toHaveCSS('box-shadow', 'none')
  await select.press('ArrowDown')
  const popup = page.getByRole('listbox')
  await expect(popup).toBeVisible()
  await expect
    .poll(async () => {
      const anchor = await select.boundingBox()
      const menu = await popup.boundingBox()
      return Boolean(
        anchor && menu && (menu.y >= anchor.y + anchor.height || menu.y + menu.height <= anchor.y),
      )
    })
    .toBe(true)
  await page.keyboard.press('Escape')
  await expect(popup).toBeHidden()
  await expect(select).toBeFocused()

  await select.click()
  await page.getByRole('option', { name: 'Example workspace', exact: true }).click()
  const submit = page.getByRole('button', { name: 'Create session' })
  await expect(submit).toBeEnabled()
  await expect(submit).toHaveCSS('background-clip', 'padding-box, border-box')
  await expect(submit).toHaveCSS('background-image', /linear-gradient.*linear-gradient/)
  await expect(submit).toHaveCSS('border-top-width', '1px')
})
