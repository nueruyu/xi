import { Sparkles } from 'lucide-react'
import { Tooltip, TooltipContent, TooltipTrigger } from '../controls/index.js'

const label = 'Automatically generated title'

export function GeneratedTitleIndicator() {
  return (
    <Tooltip>
      <TooltipTrigger
        render={<span className="inline-flex shrink-0 text-muted-foreground" />}
        role="img"
        aria-label={label}
        title=""
      >
        <Sparkles aria-hidden="true" className="size-3" />
      </TooltipTrigger>
      <TooltipContent>{label}</TooltipContent>
    </Tooltip>
  )
}
