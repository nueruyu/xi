import { allowedHttpsHosts } from '@/domain/environment'
import { Button } from 'coding-agent-ui'
import { environmentPolicyTemplate } from '@/application/environment-policy'

export function EnvironmentPolicyInput({
  label,
  repositories,
  value,
  parentPolicy = '',
  disabled,
  onChange,
}: {
  label: string
  repositories: readonly string[]
  parentPolicy?: string
  value: string
  disabled: boolean
  onChange: (text: string) => void
}) {
  const example = environmentPolicyTemplate(repositories)
  let preview: string
  try {
    const hosts = allowedHttpsHosts(value, allowedHttpsHosts(parentPolicy))
    preview = hosts.join(', ') || 'None (offline)'
  } catch (error) {
    preview = error instanceof Error ? error.message : 'Invalid policy'
  }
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
      <p className="quiet">Effective HTTPS hosts: {preview}</p>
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
