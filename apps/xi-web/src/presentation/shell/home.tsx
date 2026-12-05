import { CodeXml } from 'lucide-react'
import { WelcomeView } from 'coding-agent-ui'

export function HomePage() {
  return (
    <WelcomeView
      icon={<CodeXml size={29} />}
      eyebrow="LOCAL CODING WORKSPACE"
      title="Pick up where you left off."
    >
      Create or open a session to work with an agent in an isolated workspace.
    </WelcomeView>
  )
}
