import { allowedHttpsHosts, webResearchPolicy } from '@/domain/environment'
import {
  Button,
  Textarea,
  Field,
  Notice,
  Row,
  PreformattedText,
  FormSection,
  Disclosure,
} from 'coding-agent-ui'
import { environmentPolicyTemplate } from './policy-template'

export function EnvironmentPolicyInput({
  label,
  repositories,
  value,
  inheritedHosts,
  inheritedPolicy,
  disabled,
  onChange,
}: {
  label: string
  repositories: readonly string[]
  inheritedHosts?: readonly string[]
  inheritedPolicy?: string
  value: string
  disabled: boolean
  onChange: (text: string) => void
}) {
  const example = environmentPolicyTemplate(repositories)
  let preview: { hosts: string; research: string } | undefined
  let previewError: string | undefined
  try {
    const hosts = allowedHttpsHosts(value, inheritedHosts)
    const research = webResearchPolicy(value, inheritedPolicy)
    preview = {
      hosts: hosts.join(', ') || 'None (offline)',
      research:
        research.mode === 'allowlist'
          ? research.allowedHosts.join(', ')
          : research.mode === 'public'
            ? 'Public HTTPS'
            : 'Disabled',
    }
  } catch (error) {
    previewError = error instanceof Error ? error.message : 'Invalid policy'
  }
  return (
    <FormSection>
      <Field>
        {label}
        <Textarea
          rows={6}
          spellCheck={false}
          value={value}
          disabled={disabled}
          onChange={(event) => onChange(event.target.value)}
        />
      </Field>
      {preview ? (
        <>
          <Notice tone="muted">VM HTTPS hosts: {preview.hosts}</Notice>
          <Notice tone="muted">Web research: {preview.research}</Notice>
        </>
      ) : (
        <Notice tone="muted">{previewError}</Notice>
      )}
      <Row wrap>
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
        <Disclosure summary="View TOML template">
          <PreformattedText>{example.text}</PreformattedText>
        </Disclosure>
      </Row>
    </FormSection>
  )
}
