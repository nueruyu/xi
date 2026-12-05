import { CopyButton } from '../controls/index.js'
import { PreformattedText } from './preformatted-text.js'

export function OutputBlock({ label, text }: { label: string; text: string }) {
  return (
    <div data-slot="output-block" className="ui-output-block copy-group">
      <div data-slot="output-heading" className="ui-output-heading">
        <span>{label}</span>
        <CopyButton label={'Copy ' + label} text={text} />
      </div>
      <PreformattedText variant="surface" tabIndex={0}>
        {text}
      </PreformattedText>
    </div>
  )
}
