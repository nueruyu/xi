import { useEffect, useState } from 'react'
import { Monitor, Moon, Sun } from 'lucide-react'

import {
  Button,
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuTrigger,
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from '@/presentation/ui'

const choices = {
  system: { label: 'System', icon: Monitor },
  light: { label: 'Light', icon: Sun },
  dark: { label: 'Dark', icon: Moon },
}
type Theme = 'light' | 'dark' | 'system'
const key = 'xi.color-theme'
function storedTheme(): Theme {
  try {
    const value = localStorage.getItem(key)
    if (value === 'light' || value === 'dark') return value
  } catch {
    /* Fall back to the system preference. */
  }
  return 'system'
}

function applyTheme(theme: Theme) {
  const dark =
    theme === 'dark' || (theme === 'system' && matchMedia('(prefers-color-scheme: dark)').matches)
  document.documentElement.dataset.theme = dark ? 'dark' : 'light'
}
applyTheme(storedTheme())

export function ThemeSelect() {
  const [menuOpen, setMenuOpen] = useState(false)
  const [theme, setTheme] = useState<Theme>(storedTheme)
  useEffect(() => {
    const media = matchMedia('(prefers-color-scheme: dark)')
    const update = () => applyTheme(theme)
    const sync = (event: StorageEvent) => {
      if (event.key === key || event.key === null) setTheme(storedTheme())
    }
    update()
    media.addEventListener('change', update)
    window.addEventListener('storage', sync)
    return () => {
      media.removeEventListener('change', update)
      window.removeEventListener('storage', sync)
    }
  }, [theme])
  const { icon: Icon, label } = choices[theme]
  return (
    <div className="theme-select">
      <TooltipProvider delay={300}>
        <DropdownMenu open={menuOpen} onOpenChange={setMenuOpen}>
          <Tooltip disabled={menuOpen}>
            <TooltipTrigger
              render={
                <DropdownMenuTrigger
                  render={
                    <Button variant="ghost" size="icon" aria-label={'Color theme: ' + label} />
                  }
                />
              }
            >
              <Icon size={17} aria-hidden="true" />
            </TooltipTrigger>
            <TooltipContent side="bottom">Color theme: {label}</TooltipContent>
          </Tooltip>
          <DropdownMenuContent align="end" aria-label="Color theme">
            <DropdownMenuRadioGroup
              value={theme}
              onValueChange={(value: Theme) => {
                setTheme(value)
                try {
                  localStorage.setItem(key, value)
                } catch {
                  /* The current tab still updates. */
                }
              }}
            >
              {Object.entries(choices).map(([value, { icon: ItemIcon, label: item }]) => (
                <DropdownMenuRadioItem key={value} value={value} closeOnClick>
                  <ItemIcon size={15} />
                  {item}
                </DropdownMenuRadioItem>
              ))}
            </DropdownMenuRadioGroup>
          </DropdownMenuContent>
        </DropdownMenu>
      </TooltipProvider>
    </div>
  )
}
