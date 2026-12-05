import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { ConfigEdit, ConfigTarget } from '@/application/environment-config'
import { useConfigPreview, useEditConfig } from '@/application/queries'

const previewDelayMs = 250

export function useConfigEditor({
  identity,
  target,
  savedTarget = target,
  text,
  savedText,
  active,
  onChange,
}: {
  identity: string
  target: ConfigTarget
  savedTarget?: ConfigTarget
  text: string
  savedText: string
  active: boolean
  onChange: (text: string) => void
}) {
  const [debounced, setDebounced] = useState(text)
  useEffect(() => {
    const timeout = setTimeout(() => setDebounced(text), previewDelayMs)
    return () => clearTimeout(timeout)
  }, [text])

  const current = useConfigPreview(target, debounced, active)
  const saved = useConfigPreview(savedTarget, savedText, active)
  const edit = useEditConfig()
  const targetKey = JSON.stringify(target)
  const latest = useRef({ identity, targetKey, text, active, onChange })
  useLayoutEffect(() => {
    latest.current = { identity, targetKey, text, active, onChange }
    return () => {
      latest.current = { ...latest.current, active: false }
    }
  }, [identity, targetKey, text, active, onChange])

  const preview = debounced === text ? current.data : undefined
  const error = debounced === text ? current.error?.message : undefined
  const editError =
    edit.variables?.text === text && JSON.stringify(edit.variables.target) === targetKey
      ? edit.error?.message
      : undefined
  const editing = edit.isPending
  const valid = !!preview && !error && !editing

  async function apply(edits: ConfigEdit[]) {
    if (!valid || !active || !edits.length) return false
    try {
      const result = await edit.mutateAsync({ target, text, edits })
      const next = latest.current
      if (
        !next.active ||
        next.identity !== identity ||
        next.targetKey !== targetKey ||
        next.text !== text
      )
        return false
      setDebounced(result.text)
      next.onChange(result.text)
      return true
    } catch {
      return false
    }
  }

  return {
    preview,
    saved: saved.data,
    error: error ?? editError,
    pending: active && (debounced !== text || current.isFetching),
    editing,
    valid,
    apply,
    retry: () => void current.refetch(),
  }
}
