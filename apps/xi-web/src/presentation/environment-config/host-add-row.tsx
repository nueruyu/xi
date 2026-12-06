import { useState } from 'react'
import { Plus } from 'lucide-react'
import { Button, Input, SettingRow } from 'coding-agent-ui'
import { hostList } from './config-fields'

export function HostAddRow({
  label,
  actionLabel,
  disabled,
  onAdd,
}: {
  label: string
  actionLabel: string
  disabled: boolean
  onAdd: (hosts: string[]) => Promise<boolean>
}) {
  const [input, setInput] = useState('')

  function addHosts() {
    const hosts = hostList(input)
    if (disabled || !hosts.length) return
    void onAdd(hosts).then((ok) => {
      if (ok) setInput('')
    })
  }

  return (
    <SettingRow
      label={
        <Input
          aria-label={label}
          value={input}
          disabled={disabled}
          placeholder="Hostname"
          onChange={(event) => setInput(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Enter') {
              event.preventDefault()
              addHosts()
            }
          }}
        />
      }
    >
      <Button
        type="button"
        variant="outline"
        size="sm"
        aria-label={actionLabel}
        disabled={disabled || !hostList(input).length}
        onClick={addHosts}
      >
        <Plus aria-hidden="true" /> Add
      </Button>
    </SettingRow>
  )
}
