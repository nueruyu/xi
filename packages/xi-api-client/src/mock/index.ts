import type { XiApi } from '../api.js'
import { MockEnvironmentApi } from './environment.js'
import { MockEnvironmentConfigApi } from './environment-config.js'
import type { MockStorage } from './models.js'
import { MockPublicationApi } from './publication.js'
import { MockRepositoryAccess } from './repository-access.js'
import { MockRunApi } from './run.js'
import { MockSessionApi } from './session.js'
import { MockSessionHistoryApi } from './session-history.js'
import { MockSessionStore } from './store.js'

export function createMockXiApi(storage: MockStorage = globalThis.localStorage): XiApi {
  const environments = new MockEnvironmentApi(storage)
  const store = new MockSessionStore(storage)
  const access = new MockRepositoryAccess()
  const runs = new MockRunApi(store, access)
  return {
    environments,
    environmentConfig: new MockEnvironmentConfigApi(store),
    sessions: new MockSessionApi(store, environments, access, (id) => runs.forgetSubmissions(id)),
    history: new MockSessionHistoryApi(store),
    runs,
    publications: new MockPublicationApi(store, access, (id, proposal, allowed) =>
      runs.finishProposal(id, proposal, allowed),
    ),
  }
}
