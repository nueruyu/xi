import { useState } from 'react'
import {
  useEnvironmentEditing,
  type EnvironmentField,
  type EnvironmentDraft,
} from '@/application/environment'

export function useEnvironmentEditor() {
  const [open, setOpen] = useState(false)
  const [key, setKey] = useState<string | null>(null)
  const [notice, setNotice] = useState('')
  const [touched, setTouched] = useState<Partial<Record<EnvironmentField, boolean>>>({})
  const [advancedOpen, setAdvancedOpen] = useState(false)
  const editing = useEnvironmentEditing(key, open)

  function touch(field: EnvironmentField) {
    setTouched((current) => ({ ...current, [field]: true }))
  }

  function show(id: string) {
    setKey(id)
    setOpen(true)
    setNotice('')
    setTouched({})
    setAdvancedOpen(false)
    editing.resetSave()
  }
  function changeOpen(next: boolean) {
    if (!editing.saving) setOpen(next)
  }
  function edit(field: keyof EnvironmentDraft, value: string) {
    editing.edit(field, value)
    if (field !== 'environmentPolicy') touch(field)
  }
  async function submit() {
    const saved = await editing.saveEnvironment()
    if (!saved) return
    setOpen(false)
    setNotice('Saved ' + saved.name + '.')
  }
  return {
    ...editing,
    touched,
    touch,
    advancedOpen,
    setAdvancedOpen,
    key,
    open,
    notice,
    show,
    changeOpen,
    edit,
    submit,
  }
}
