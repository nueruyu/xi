import { createEnvironmentDraftStore } from '@/application/environment'
import { createVersionedStorage } from '@/infrastructure/storage'
import { environmentDraftMigrator } from './migrations'

const storageKey = 'xi.environment-drafts'

export function browserEnvironmentDrafts() {
  const storage = createVersionedStorage(() => window.sessionStorage, environmentDraftMigrator)
  const store = createEnvironmentDraftStore(storage.load(storageKey)?.drafts)
  store.subscribe((state, previous) => {
    if (state.drafts !== previous.drafts) storage.save(storageKey, { drafts: state.drafts })
  })
  return store
}
