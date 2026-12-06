import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { ConfigEdit, ConfigTarget } from './index'
import { sameConfig } from './config-comparison'
import { useConfigPreview, useEditConfig } from '@/application/queries'

const previewDelayMs = 250

export function useConfigEditor({
  identity,
  target,
  savedTarget = target,
  text,
  savedText,
  active,
  validTarget = true,
  onChange,
}: {
  identity: string
  target: ConfigTarget
  savedTarget?: ConfigTarget
  text: string
  savedText: string
  active: boolean
  validTarget?: boolean
  onChange: (text: string) => void
}) {
  const requestKey = JSON.stringify({ identity, target, text })
  const [debounced, setDebounced] = useState(requestKey)
  useEffect(() => {
    const timeout = setTimeout(() => setDebounced(requestKey), previewDelayMs)
    return () => clearTimeout(timeout)
  }, [requestKey])

  const ready = active && validTarget && debounced === requestKey
  const current = useConfigPreview(target, text, ready)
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

  const preview = ready && !current.error ? current.data : undefined
  const error = ready ? current.error?.message : undefined
  const editError =
    ready && edit.variables?.text === text && JSON.stringify(edit.variables.target) === targetKey
      ? edit.error?.message
      : undefined
  const [lastValid, setLastValid] = useState<{
    identity: string
    preview: NonNullable<typeof preview>
  }>()
  useEffect(() => {
    if (preview) setLastValid({ identity, preview })
  }, [identity, preview])
  const displayPreview =
    preview ?? (lastValid?.identity === identity ? lastValid.preview : undefined)
  const editing = edit.isPending
  const valid = !!preview && !editing
  const changed =
    preview && saved.data
      ? !sameConfig(preview.resolution, saved.data.resolution, target.scope)
      : text !== savedText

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
      setDebounced(JSON.stringify({ identity, target, text: result.text }))
      next.onChange(result.text)
      return true
    } catch {
      return false
    }
  }

  return {
    preview,
    changed,
    displayPreview,
    saved: saved.data,
    error: error ?? editError,
    pending: active && validTarget && (!ready || current.isFetching),
    unavailable: active && !validTarget,
    editing,
    valid,
    apply,
    retry: () => void current.refetch(),
  }
}
