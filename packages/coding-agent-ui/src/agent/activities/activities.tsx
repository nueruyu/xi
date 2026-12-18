import { useEffect, useState, type ComponentProps, type ReactNode } from 'react'
import { Bot, Brain, ChevronRight, PanelRight, Terminal } from 'lucide-react'
import { Button } from '../../ui/controls/index.js'
import { ActivityIndicator, Disclosure, DisclosureBody } from '../../ui/content/index.js'
import { Stack } from '../../ui/layout/index.js'
import { MessageMarkdown } from '../../ui/content/index.js'
import Markdown from 'react-markdown'

type Foldout = Pick<ComponentProps<'details'>, 'open' | 'onToggle'>

const secondsPerMinute = 60
const millisecondsPerSecond = 1000
const reasoningPreviewLength = 160

export function elapsedLabel(start: string, endMs: number) {
  const seconds = Math.max(0, Math.floor((endMs - Date.parse(start)) / millisecondsPerSecond))
  if (!Number.isFinite(seconds)) return null
  return seconds < secondsPerMinute
    ? seconds + 's'
    : Math.floor(seconds / secondsPerMinute) + 'm ' + (seconds % secondsPerMinute) + 's'
}

function Elapsed({
  start,
  end,
  running,
}: {
  start?: string | null
  end?: string | null
  running: boolean
}) {
  const [now, setNow] = useState(Date.now)
  useEffect(() => {
    if (!running || !start) return
    const timer = window.setInterval(() => setNow(Date.now()), millisecondsPerSecond)
    return () => window.clearInterval(timer)
  }, [running, start])
  if (!start || (!running && !end)) return null
  const label = elapsedLabel(start, end ? Date.parse(end) : now)
  return label && <span className="tool-time">{label}</span>
}

export function ToolActivity({
  title,
  subject,
  state,
  failed,
  start,
  end,
  running,
  repository,
  failure,
  onInspect,
  children,
  ...foldout
}: Foldout & {
  title: string
  subject?: string | null
  state: string
  failed?: boolean
  start?: string | null
  end?: string | null
  running: boolean
  repository?: string | null
  failure?: string | null
  onInspect?: () => void
  children: ReactNode
}) {
  return (
    <div className="tool-activity">
      <Disclosure
        data-slot="tool-step"
        data-activity-kind="tool"
        variant="activity"
        {...foldout}
        summary={
          <>
            <Terminal size={14} />
            <span className="tool-name">{title}</span>
            {subject != null && <span className="tool-subject">{subject}</span>}
            <span className="tool-state" data-failed={failed || undefined}>
              {state}
            </span>
            <Elapsed start={start} end={end} running={running} />
            {onInspect && (
              <Button
                variant="ghost"
                size="icon-sm"
                data-slot="activity-inspect"
                aria-label="Inspect tool execution"
                onClick={(event) => {
                  event.preventDefault()
                  event.stopPropagation()
                  onInspect()
                }}
              >
                <PanelRight />
              </Button>
            )}
          </>
        }
      >
        {foldout.open && (
          <DisclosureBody>
            {repository && <code className="tool-repository">{repository}</code>}
            {children}
          </DisclosureBody>
        )}
      </Disclosure>
      {!foldout.open && failure && (
        <p className="tool-failure run-error" role="status">
          {failure}
        </p>
      )}
    </div>
  )
}

export function ReasoningActivity({ text, ...foldout }: Foldout & { text: string }) {
  const excerpt = text.trim().slice(0, reasoningPreviewLength).replace(/\s+/g, ' ')
  return (
    <Disclosure
      data-slot="reasoning-step"
      data-activity-kind="reasoning"
      variant="activity"
      {...foldout}
      summary={
        <>
          <Brain size={14} />
          <span className="reasoning-subject">
            <Markdown allowedElements={['strong', 'em', 'code']} unwrapDisallowed>
              {excerpt}
            </Markdown>
            {text.trim().length > reasoningPreviewLength ? '…' : ''}
          </span>
        </>
      }
    >
      {foldout.open && (
        <DisclosureBody>
          <MessageMarkdown text={text} />
        </DisclosureBody>
      )}
    </Disclosure>
  )
}

export function ActivityGroup({
  label,
  active = false,
  activeLabel = 'Generating reasoning',
  children,
  ...foldout
}: Foldout & {
  label: string
  active?: boolean
  activeLabel?: string
  children: ReactNode
}) {
  return (
    <Disclosure
      data-slot="run-activity"
      {...foldout}
      summary={
        <>
          <span className="activity-group-label">{label}</span>
          {active && <ActivityIndicator aria-label={activeLabel} />}
        </>
      }
    >
      {foldout.open && (
        <Stack gap="sm" data-slot="run-activity-entries">
          {children}
        </Stack>
      )}
    </Disclosure>
  )
}

export function InferenceGroup({
  label,
  active = false,
  onInspect,
  children,
}: {
  label?: string
  active?: boolean
  onInspect?: () => void
  children: ReactNode
}) {
  return (
    <div data-slot="inference-group">
      <div data-slot="inference-group-heading">
        <Bot size={14} data-slot="activity-group-icon" aria-hidden="true" />
        {label && <span className="activity-group-label">{label}</span>}
        {active && <ActivityIndicator aria-label="Inference in progress" />}
        <span data-slot="activity-group-separator" aria-hidden="true" />
        {onInspect && (
          <Button
            variant="ghost"
            size="icon-sm"
            data-slot="activity-inspect"
            aria-label="Inspect inference"
            onClick={onInspect}
          >
            <PanelRight />
          </Button>
        )}
      </div>
      <Stack gap="sm" data-slot="inference-group-entries">
        {children}
      </Stack>
    </div>
  )
}

export function ActivityEntry({
  icon,
  children,
  detail,
  announce,
}: {
  icon?: ReactNode
  children: ReactNode
  detail?: ReactNode
  announce?: boolean
}) {
  return (
    <div data-slot="activity-row" role={announce ? 'status' : undefined}>
      {icon}
      <span>{children}</span>
      {detail}
    </div>
  )
}

export function ActivityDisclosure({
  summary,
  children,
  ...foldout
}: Foldout & {
  summary: ReactNode
  children: ReactNode
}) {
  return (
    <Disclosure data-slot="activity-row" {...foldout} summary={summary}>
      {children}
    </Disclosure>
  )
}

export function ActivityError({ title, children }: { title?: string; children: ReactNode }) {
  return (
    <div className="run-error" role="status">
      {title && <strong>{title}</strong>}
      {children}
    </div>
  )
}

export function ActivityLink({
  href,
  icon,
  children,
}: {
  href?: string
  icon: ReactNode
  children: ReactNode
}) {
  return (
    <a className="result-link" href={href} target="_blank" rel="noreferrer">
      {icon}
      <span>{children}</span>
      <ChevronRight size={14} />
    </a>
  )
}
