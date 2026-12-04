import { CopyButton } from './copy-button.js'
import { PreformattedText } from './preformatted-text.js'
import { cn } from './cn.js'

export function OutputBlock({
  label,
  text,
  className,
}: {
  label: string
  text: string
  className?: string
}) {
  return (
    <div data-slot="output-block" className={cn('ui-output-block copy-group', className)}>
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
