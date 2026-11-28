import type { EnvironmentGateway } from '@/application/ports'
import { MockSessionStore } from './store'
import { MockRepositoryAccess } from './repository-access'
import { MockSessionGateway } from './session'
import { MockRunGateway } from './run'
import { MockSessionHistoryGateway } from './session-history'
import { MockPublicationGateway } from './publication'

export function createSessionSimulator(environments: EnvironmentGateway) {
  const store = new MockSessionStore()
  const access = new MockRepositoryAccess()
  const runs = new MockRunGateway(store, access)
  return {
    sessions: new MockSessionGateway(store, environments, access, (id) =>
      runs.forgetSubmissions(id),
    ),
    history: new MockSessionHistoryGateway(store),
    runs,
    publications: new MockPublicationGateway(store, access, (id, proposal, allowed) =>
      runs.finishProposal(id, proposal, allowed),
    ),
  }
}
