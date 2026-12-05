import { createJSONStorage } from 'zustand/middleware'
import { createEnvironmentDraftStore, type EnvironmentDraft } from '@/application/environment'
import { legacyPolicy } from '@xi/shared/network-policy'

function migrateDrafts(state: unknown) {
  const { drafts } = state as {
    drafts: Record<string, EnvironmentDraft & { httpsHosts?: string; repositoryPolicy?: string }>
  }
  return {
    drafts: Object.fromEntries(
      Object.entries(drafts).map(([key, { httpsHosts, repositoryPolicy, ...draft }]) => [
        key,
        {
          ...draft,
          environmentPolicy:
            httpsHosts === undefined
              ? repositoryPolicy
              : legacyPolicy(repositoryPolicy ?? '', httpsHosts.split(/\s+/).filter(Boolean)),
        },
      ]),
    ),
  }
}

export function browserEnvironmentDrafts() {
  return createEnvironmentDraftStore({
    name: 'xi.environment-drafts',
    version: 1,
    storage: createJSONStorage(() => window.sessionStorage),
    migrate: migrateDrafts,
  })
}
