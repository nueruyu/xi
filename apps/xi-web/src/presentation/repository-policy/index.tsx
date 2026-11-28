import { Button } from '@/presentation/ui'
import { repositoryPolicyTemplate } from '@/application/repository-policy'

export function RepositoryPolicyInput({
  label,
  repositories,
  value,
  disabled,
  onChange,
}: {
  label: string
  repositories: readonly string[]
  value: string
  disabled: boolean
  onChange: (text: string) => void
}) {
  const example = repositoryPolicyTemplate(repositories)
  return (
    <div className="repository-policy-input">
      <label>
        {label}
        <textarea
          rows={6}
          spellCheck={false}
          value={value}
          disabled={disabled}
          onChange={(event) => onChange(event.target.value)}
        />
      </label>
      <div className="network-setting">
        {!value.trim() && (
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={disabled || !example.canInsert}
            onClick={() => onChange(example.text)}
          >
            Insert template
          </Button>
        )}
        <details>
          <summary>View TOML template</summary>
          <pre>{example.text}</pre>
        </details>
      </div>
    </div>
  )
}
