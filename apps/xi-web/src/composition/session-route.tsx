import { useParams } from '@tanstack/react-router'
import { CopyProvider } from 'coding-agent-ui'
import { SessionPage } from '@/presentation/sessions'

export function SessionRoute() {
  const { sessionId } = useParams({ from: '/sessions/$sessionId' })
  return (
    <CopyProvider key={sessionId}>
      <SessionPage sessionId={sessionId} />
    </CopyProvider>
  )
}
