import { useSyncExternalStore } from 'react'

const mobile = '(max-width: 680px)'

function subscribe(callback: () => void) {
  const query = window.matchMedia(mobile)
  query.addEventListener('change', callback)
  return () => query.removeEventListener('change', callback)
}

export function useMobileSidebar() {
  return useSyncExternalStore(subscribe, () => window.matchMedia(mobile).matches)
}
