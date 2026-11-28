import { Button } from '@/presentation/ui/button'
import template from './repository-policy.toml?raw'

export function RepositoryPolicyInput({ label, repositories, value, disabled, onChange }: {
  label: string
  repositories: readonly string[]
  value: string
  disabled: boolean
  onChange: (text: string) => void
}) {
  const slugs = new Set(repositories.map(repository => repository.trim().replace(/^https:\/\/github\.com\//i, '').replace(/\/$/, '').replace(/\.git$/, '').toLowerCase())
    .filter(slug => /^[a-z0-9_.][a-z0-9_.-]*\/[a-z0-9_.][a-z0-9_.-]*$/.test(slug)
      && slug.split('/').every(part => !['.', '..', '.git'].includes(part))))
  const example = slugs.size
    ? [...slugs].map(slug => template.replace('"owner/repository"', JSON.stringify(slug))).join('\n')
    : template
  return <div className="repository-policy-input">
    <label>{label}<textarea rows={6} spellCheck={false} value={value} disabled={disabled}
      onChange={event => onChange(event.target.value)} /></label>
    <div className="network-setting">
      {!value.trim() && <Button type="button" variant="outline" size="sm" disabled={disabled || !slugs.size}
        onClick={() => onChange(example)}>Insert template</Button>}
      <details><summary>View TOML template</summary><pre>{example}</pre></details>
    </div>
  </div>
}
