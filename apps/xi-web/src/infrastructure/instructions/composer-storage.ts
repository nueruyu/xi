import { createInstructionComposerStore } from '@/application/run'
import { createVersionedStorage } from '@/infrastructure/storage'
import { composerMigrator, decodeComposer } from './migrations'

const draftKey = (sessionId: string) => `xi.session-draft.${sessionId}`

export function createBrowserInstructionComposerStore() {
  const newSubmissionId = () => crypto.randomUUID()
  const storage = createVersionedStorage(
    () => window.sessionStorage,
    composerMigrator(newSubmissionId),
    decodeComposer,
  )
  return createInstructionComposerStore(
    {
      load: (sessionId) => storage.load(draftKey(sessionId)),
      save: (sessionId, state) => storage.save(draftKey(sessionId), state),
    },
    newSubmissionId,
  )
}
