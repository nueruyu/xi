import { createLayoutPreferencesStore } from '@/application/layout-preferences'
import { createVersionedStorage } from '@/infrastructure/storage'
import { layoutPreferencesMigrator } from './migrations'

const storageKey = 'xi.layout-preferences'

export function browserLayoutPreferences(
  access: () => Pick<Storage, 'getItem' | 'setItem'> = () => window.localStorage,
) {
  const storage = createVersionedStorage(access, layoutPreferencesMigrator)
  const store = createLayoutPreferencesStore(storage.load(storageKey)?.inspectorOpen)
  store.subscribe((state, previous) => {
    if (state.inspectorOpen !== previous.inspectorOpen) {
      storage.save(storageKey, { inspectorOpen: state.inspectorOpen })
    }
  })
  return store
}
