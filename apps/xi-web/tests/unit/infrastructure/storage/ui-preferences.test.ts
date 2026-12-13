import { expect, it, vi } from 'vitest'
import { browserUiPreferences } from '@/infrastructure/ui-preferences'

function memoryStorage(initial: Record<string, string> = {}) {
  const values = new Map(Object.entries(initial))
  const storage = {
    getItem: (key: string) => values.get(key) ?? null,
    setItem: vi.fn((key: string, value: string) => {
      values.set(key, value)
    }),
  }
  return { access: () => storage, storage }
}

it('restores inspector visibility and width together from versioned storage', () => {
  const { access, storage } = memoryStorage()
  const preferences = browserUiPreferences(access)
  expect(preferences.getState().preferences).toEqual({
    inspectorOpen: false,
    inspectorWidthFraction: 0.46,
  })
  preferences.getState().setInspectorOpen(true)
  preferences.getState().setInspectorWidthFraction(0.35)
  expect(browserUiPreferences(access).getState().preferences).toEqual({
    inspectorOpen: true,
    inspectorWidthFraction: 0.35,
  })
  expect(storage.setItem).toHaveBeenCalledTimes(2)
  preferences.getState().setInspectorWidthFraction(0.35)
  expect(storage.setItem).toHaveBeenCalledTimes(2)
  preferences.getState().setInspectorOpen(false)
  expect(browserUiPreferences(access).getState().preferences.inspectorOpen).toBe(false)
})

it('imports the old width once and prefers subsequent versioned settings', () => {
  const { access, storage } = memoryStorage({ 'xi.session-details-width': '0.6' })
  const preferences = browserUiPreferences(access)
  expect(preferences.getState().preferences.inspectorWidthFraction).toBe(0.6)
  expect(storage.setItem).toHaveBeenCalledTimes(1)
  expect(browserUiPreferences(access).getState().preferences.inspectorWidthFraction).toBe(0.6)
  expect(storage.setItem).toHaveBeenCalledTimes(1)
  preferences.getState().setInspectorWidthFraction(0.4)
  expect(browserUiPreferences(access).getState().preferences.inspectorWidthFraction).toBe(0.4)
})

it.each(['invalid', '0', '1', 'Infinity'])('ignores invalid legacy widths: %s', (width) => {
  const { access } = memoryStorage({ 'xi.session-details-width': width })
  expect(browserUiPreferences(access).getState().preferences.inspectorWidthFraction).toBe(0.46)
})
