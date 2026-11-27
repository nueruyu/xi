import { create } from 'zustand'

export const useSidebar = create<{ open: boolean; toggle(): void }>((set) => ({
  open: true,
  toggle: () => set((state) => ({ open: !state.open })),
}))
