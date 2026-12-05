import { useState } from 'react'
import {
  Button,
  CopyButton,
  FileDiffs,
  Input,
  ResizeHandle,
  SplitPane,
  TabbedPane,
} from '../../src/index'

export function CopyFixture() {
  return <CopyButton label="Copy result" text="Result text" showLabel />
}

const patch = [
  'diff --git a/sample.txt b/sample.txt',
  'new file mode 100644',
  '--- /dev/null',
  '+++ b/sample.txt',
  '@@ -0,0 +1,230 @@',
  ...Array.from({ length: 230 }, (_, index) =>
    index === 5 ? '+needle one' : index === 220 ? '+needle two' : '+line ' + (index + 1),
  ),
  '',
].join('\n')

export function DiffFixture() {
  return <FileDiffs patch={patch} label="Changes" />
}

export function ResizeFixture() {
  const [width, setWidth] = useState(300)
  const [draft, setDraft] = useState<number | null>(null)
  return (
    <>
      <p>Committed width: {width}</p>
      <SplitPane
        mode="split"
        secondaryWidth={draft ?? width}
        secondary={<p>Details</p>}
        handle={
          <ResizeHandle
            aria-label="Resize details"
            value={draft ?? width}
            min={200}
            max={400}
            side="end"
            onResize={setDraft}
            onCommit={(value) => {
              setWidth(value)
              setDraft(null)
            }}
            onCancel={() => setDraft(null)}
          />
        }
      >
        <p>Conversation</p>
      </SplitPane>
    </>
  )
}

export function PaneFixture() {
  const [open, setOpen] = useState(true)
  const [expanded, setExpanded] = useState(false)
  const [tab, setTab] = useState<'changes' | 'notes'>('changes')
  return (
    <>
      <Button onClick={() => setOpen(true)}>Open details</Button>
      <TabbedPane
        id="details"
        label="Details"
        open={open}
        value={tab}
        tabs={[
          { value: 'changes', label: 'Changes', content: <p>File changes</p> },
          {
            value: 'notes',
            label: 'Notes',
            content: <Input aria-label="Notes" />,
            keepMounted: true,
          },
        ]}
        onChange={setTab}
        onClose={() => setOpen(false)}
        expanded={expanded}
        onToggleExpanded={() => setExpanded((value) => !value)}
        expandLabel="Expand details"
        closeLabel="Close details"
      />
    </>
  )
}
