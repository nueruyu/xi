import { useEffect, useState } from 'react'
import { Monitor, Moon, Sun } from 'lucide-react'

type Theme = 'light' | 'dark' | 'system'
const key = 'xi.color-theme'
function storedTheme(): Theme {
  try {
    const value = localStorage.getItem(key)
    if (value === 'light' || value === 'dark') return value
  } catch { /* Fall back to the system preference. */ }
  return 'system'
}

function applyTheme(theme: Theme) {
  const dark = theme === 'dark' || (theme === 'system' && matchMedia('(prefers-color-scheme: dark)').matches)
  document.documentElement.dataset.theme = dark ? 'dark' : 'light'
}
applyTheme(storedTheme())

export function ThemeSelect() {
  const [theme, setTheme] = useState<Theme>(storedTheme)
  useEffect(() => {
    const media = matchMedia('(prefers-color-scheme: dark)')
    const update = () => applyTheme(theme)
    const sync = (event: StorageEvent) => { if (event.key === key || event.key === null) setTheme(storedTheme()) }
    update()
    media.addEventListener('change', update)
    window.addEventListener('storage', sync)
    return () => {
      media.removeEventListener('change', update)
      window.removeEventListener('storage', sync)
    }
  }, [theme])
  const Icon = theme === 'system' ? Monitor : theme === 'dark' ? Moon : Sun
  return <label className="theme-select"><Icon size={15} aria-hidden="true" />
    <select aria-label="Color theme" value={theme} onChange={(event) => {
      const value = event.target.value as Theme
      setTheme(value)
      try { localStorage.setItem(key, value) } catch { /* The current tab still updates. */ }
    }}>
      <option value="system">System</option><option value="light">Light</option><option value="dark">Dark</option>
    </select>
  </label>
}
