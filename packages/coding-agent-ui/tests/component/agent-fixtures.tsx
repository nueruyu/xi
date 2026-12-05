import { useState } from 'react'
import {
  ActivityGroup,
  ApprovalCard,
  ApprovalList,
  AssistantMessage,
  Button,
  Composer,
  Dialog,
  ReviewDialog,
  StreamingMessage,
  ToolActivity,
} from '../../src/index'

export function ComposerFixture() {
  const [value, setValue] = useState('')
  const [followUp, setFollowUp] = useState(false)
  const [submitted, setSubmitted] = useState(0)
  const [added, setAdded] = useState(0)
  return (
    <>
      <Composer
        value={value}
        onChange={setValue}
        onSubmit={() => setSubmitted((count) => count + 1)}
        onFollowUp={followUp ? () => setAdded((count) => count + 1) : undefined}
        submitLabel="Start run"
        buttonLabel="Start run"
        shortcut="Ctrl+Enter"
        canSubmit={!!value.trim()}
        placeholder="Enter instruction"
      />
      <Button onClick={() => setFollowUp(true)}>Enable follow-up</Button>
      <p>Submitted: {submitted}</p>
      <p>Follow-ups: {added}</p>
    </>
  )
}

export function ActivityFixture() {
  const [groupOpen, setGroupOpen] = useState(false)
  const [toolOpen, setToolOpen] = useState(false)
  return (
    <ActivityGroup
      label="Activity"
      open={groupOpen}
      onToggle={(event) => setGroupOpen(event.currentTarget.open)}
    >
      <ToolActivity
        title="Shell"
        state="Failed"
        failed
        running={false}
        failure="Command failed"
        start="2026-01-01T00:00:00Z"
        end="2026-01-01T00:01:05Z"
        repository="example/repo"
        open={toolOpen}
        onToggle={(event) => setToolOpen(event.currentTarget.open)}
      >
        <p>Full tool output</p>
      </ToolActivity>
    </ActivityGroup>
  )
}

export function MessageFixture() {
  const [text, setText] = useState('Start')
  const [animate, setAnimate] = useState(true)
  const [loading, setLoading] = useState(false)
  const [loaded, setLoaded] = useState(false)
  return (
    <>
      <StreamingMessage kind="reasoning" text={text} animate={animate} />
      <Button onClick={() => setText('Start one')}>Append</Button>
      <Button onClick={() => setText('Start one two')}>Append again</Button>
      <Button onClick={() => setText('Replacement')}>Replace</Button>
      <Button onClick={() => setAnimate(false)}>Disable animation</Button>
      <AssistantMessage
        id="deferred"
        text="Full message"
        load={loaded ? undefined : () => setLoading(true)}
        loading={loading}
        deferredId={loaded ? undefined : 1}
      />
      <Button onClick={() => setLoaded(true)}>Finish loading</Button>
    </>
  )
}

export function ApprovalFixture() {
  const [open, setOpen] = useState(false)
  const [decision, setDecision] = useState('Pending')
  return (
    <>
      <ApprovalList label="Approvals">
        <ApprovalCard title="Publish changes" description="Review the proposed changes">
          <Button onClick={() => setOpen(true)}>Review</Button>
        </ApprovalCard>
      </ApprovalList>
      <Dialog open={open} onOpenChange={setOpen}>
        <ReviewDialog
          title="Review publication"
          actions={
            <>
              <Button
                onClick={() => {
                  setDecision('Approved')
                  setOpen(false)
                }}
              >
                Approve
              </Button>
              <Button
                onClick={() => {
                  setDecision('Rejected')
                  setOpen(false)
                }}
              >
                Reject
              </Button>
            </>
          }
        >
          <p>Proposed patch</p>
        </ReviewDialog>
      </Dialog>
      <p>Decision: {decision}</p>
    </>
  )
}
