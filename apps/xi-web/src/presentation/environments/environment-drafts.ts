import { create } from 'zustand'
import { createJSONStorage, persist } from 'zustand/middleware'
import type { Environment } from '@/domain/environment'

export interface EnvironmentDraft {
  name: string
  httpsHosts: string
  image: string
  repositories: string
}

interface EnvironmentDrafts {
  selection: string | null
  drafts: Record<string, EnvironmentDraft>
  select: (id: string | null) => void
  edit: (key: string, draft: EnvironmentDraft) => void
  discard: (key: string) => void
  saved: (key: string, submitted: EnvironmentDraft | undefined, environment: Environment) => void
}

function withoutDraft(drafts: EnvironmentDrafts['drafts'], key: string) {
  const next = { ...drafts }
  delete next[key]
  return next
}

export const useEnvironmentDrafts = create<EnvironmentDrafts>()(persist(
  (set) => ({
    selection: null,
    drafts: {},
    select: (selection) => set({ selection }),
    edit: (key, draft) => set(({ drafts }) => ({ drafts: { ...drafts, [key]: draft } })),
    discard: (key) => set(({ drafts }) => ({ drafts: withoutDraft(drafts, key) })),
    saved: (key, submitted, environment) => set((state) => {
      if (state.drafts[key] !== submitted) return state
      return {
        selection: (state.selection ?? 'new') === key ? environment.id : state.selection,
        drafts: withoutDraft(state.drafts, key),
      }
    }),
  }),
  {
    name: 'xi.environment-drafts',
    storage: createJSONStorage(() => window.sessionStorage),
    partialize: ({ selection, drafts }) => ({ selection, drafts }),
  },
))
