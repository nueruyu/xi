import { create } from 'zustand'
import { createJSONStorage, persist } from 'zustand/middleware'

import { legacyPolicy } from '@/domain/environment'
import type { EnvironmentDraft } from './environment-form'

interface EnvironmentDrafts {
  drafts: Record<string, EnvironmentDraft>
  edit: (key: string, draft: EnvironmentDraft) => void
  discard: (key: string) => void
  saved: (key: string, submitted: EnvironmentDraft | undefined) => void
}

function withoutDraft(drafts: EnvironmentDrafts['drafts'], key: string) {
  const next = { ...drafts }
  delete next[key]
  return next
}

export const useEnvironmentDrafts = create<EnvironmentDrafts>()(
  persist(
    (set) => ({
      drafts: {},
      edit: (key, draft) => set(({ drafts }) => ({ drafts: { ...drafts, [key]: draft } })),
      discard: (key) => set(({ drafts }) => ({ drafts: withoutDraft(drafts, key) })),
      saved: (key, submitted) =>
        set((state) => {
          if (state.drafts[key] !== submitted) return state
          return {
            drafts: withoutDraft(state.drafts, key),
          }
        }),
    }),
    {
      name: 'xi.environment-drafts',
      version: 1,
      migrate: (state) => {
        const { drafts } = state as {
          drafts: Record<
            string,
            EnvironmentDraft & { httpsHosts?: string; repositoryPolicy?: string }
          >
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
      },
      storage: createJSONStorage(() => window.sessionStorage),
      partialize: ({ drafts }) => ({ drafts }),
    },
  ),
)
