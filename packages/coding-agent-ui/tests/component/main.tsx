import { createRoot } from 'react-dom/client'
import { CopyProvider } from '../../src/index'
import { ActivityFixture, ApprovalFixture, ComposerFixture, MessageFixture } from './agent-fixtures'
import { CopyFixture, DiffFixture, PaneFixture, ResizeFixture } from './ui-fixtures'
import './styles.css'

const fixtures = {
  composer: ComposerFixture,
  activity: ActivityFixture,
  approval: ApprovalFixture,
  message: MessageFixture,
  copy: CopyFixture,
  diff: DiffFixture,
  pane: PaneFixture,
  resize: ResizeFixture,
}

const name = new URLSearchParams(location.search).get('case')
if (!name || !Object.hasOwn(fixtures, name)) throw new Error('Unknown component fixture')
const Fixture = fixtures[name as keyof typeof fixtures]

createRoot(document.getElementById('root')!).render(
  <CopyProvider>
    <Fixture />
  </CopyProvider>,
)
