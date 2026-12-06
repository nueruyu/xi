import { useConfigEditor } from '@/application/environment-config'
import { useSaveEnvironment } from '@/application/queries'
import { useEnvironmentDrafts } from './draft-context'
import {
  environmentDraft,
  environmentInput,
  sameEnvironmentFields,
  validateEnvironment,
  type EnvironmentDraft,
} from './environment-form'
import { useEnvironmentCatalog } from './use-environment-catalog'

export function useEnvironmentEditing(key: string | null, active: boolean) {
  const catalog = useEnvironmentCatalog()
  const save = useSaveEnvironment()
  const { drafts, edit: setDraft, saved: markSaved } = useEnvironmentDrafts()
  const selected = catalog.items.find((env) => env.id === key)
  const draft = (key && drafts[key]) || environmentDraft(selected)
  const input = environmentInput(draft, selected)
  const errors = validateEnvironment(input)
  const config = useConfigEditor({
    identity: key ?? '',
    target: { scope: 'environment', repositories: input.repositories },
    savedTarget: { scope: 'environment', repositories: selected?.repositories ?? [] },
    text: input.environmentPolicy,
    savedText: selected?.environmentPolicy ?? '',
    active,
    // Repository membership is required to save an environment, but not to preview defaults.
    validTarget: input.repositories.length === 0 || !errors.repositories,
    onChange: (text) => edit('environmentPolicy', text),
  })
  const changed =
    !sameEnvironmentFields(input, environmentInput(environmentDraft(selected), selected)) ||
    config.changed
  const canSave = Boolean(
    key &&
    !save.isPending &&
    !Object.keys(errors).length &&
    config.valid &&
    (key === 'new' || (selected && changed)),
  )

  function edit(field: keyof EnvironmentDraft, value: string) {
    if (key) setDraft(key, { ...draft, [field]: value })
  }

  async function saveEnvironment() {
    if (!canSave || !key) return
    try {
      const saved = await save.mutateAsync({ id: selected?.id, input })
      markSaved(key, drafts[key])
      return saved
    } catch {
      return undefined
    }
  }

  return {
    catalog,
    config,
    changed,
    errors,
    draft,
    repositories: input.repositories,
    policy: input.environmentPolicy,
    edit,
    saveEnvironment,
    resetSave: () => save.reset(),
    canSave,
    saving: save.isPending,
    saveError: save.error?.message,
  }
}
