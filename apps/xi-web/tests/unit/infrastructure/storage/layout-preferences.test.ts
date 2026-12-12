import { expect, it, vi } from 'vitest'
import { browserLayoutPreferences } from '@/infrastructure/layout-preferences'

it('restores changes to inspector visibility from versioned browser storage', () => {
  const values = new Map<string, string>()
  const storage = {
    getItem: (key: string) => values.get(key) ?? null,
    setItem: vi.fn((key: string, value: string) => {
      values.set(key, value)
    }),
  }
  const access = () => storage
  const preferences = browserLayoutPreferences(access)
  expect(preferences.getState().inspectorOpen).toBe(false)
  preferences.getState().setInspectorOpen(true)
  expect(browserLayoutPreferences(access).getState().inspectorOpen).toBe(true)
  expect(storage.setItem).toHaveBeenCalledTimes(1)
  preferences.getState().setInspectorOpen(false)
  expect(browserLayoutPreferences(access).getState().inspectorOpen).toBe(false)
})
