import { createUiPreferencesStore } from '@/application/ui-preferences'
import { createVersionedStorage } from '@/infrastructure/storage'
import { uiPreferencesMigrator } from './migrations'

const storageKey = 'xi.ui-preferences'
const legacyInspectorWidthKey = 'xi.session-details-width'

function readLegacyInspectorWidth(access: () => Pick<Storage, 'getItem'>) {
  try {
    const value = Number(access().getItem(legacyInspectorWidthKey))
    return value > 0 && value < 1 ? value : undefined
  } catch {
    return undefined
  }
}

export function browserUiPreferences(
  access: () => Pick<Storage, 'getItem' | 'setItem'> = () => window.localStorage,
) {
  const storage = createVersionedStorage(access, uiPreferencesMigrator)
  const restored = storage.load(storageKey)
  const legacyWidth = restored ? undefined : readLegacyInspectorWidth(access)
  const store = createUiPreferencesStore(restored ?? { inspectorWidthFraction: legacyWidth })
  if (legacyWidth !== undefined) storage.save(storageKey, store.getState().preferences)
  store.subscribe((state, previous) => {
    if (state.preferences !== previous.preferences) storage.save(storageKey, state.preferences)
  })
  return store
}
