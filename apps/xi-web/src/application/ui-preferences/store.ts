import { createStore } from 'zustand/vanilla'

export interface UiPreferences {
  inspectorOpen: boolean
  inspectorWidthFraction: number
}

export interface UiPreferencesState {
  preferences: UiPreferences
  setInspectorOpen: (open: boolean) => void
  setInspectorWidthFraction: (fraction: number) => void
}

export function createUiPreferencesStore({
  inspectorOpen = false,
  inspectorWidthFraction = 0.46,
}: Partial<UiPreferences> = {}) {
  return createStore<UiPreferencesState>()((set) => ({
    preferences: { inspectorOpen, inspectorWidthFraction },
    setInspectorOpen: (open) =>
      set((state) =>
        state.preferences.inspectorOpen === open
          ? state
          : { preferences: { ...state.preferences, inspectorOpen: open } },
      ),
    setInspectorWidthFraction: (fraction) =>
      set((state) =>
        fraction <= 0 ||
        fraction >= 1 ||
        !Number.isFinite(fraction) ||
        state.preferences.inspectorWidthFraction === fraction
          ? state
          : { preferences: { ...state.preferences, inspectorWidthFraction: fraction } },
      ),
  }))
}
