import { CodeXml } from 'lucide-react'

export function HomePage() {
  return (
    <div className="welcome">
      <span className="welcome-icon">
        <CodeXml size={29} />
      </span>
      <p className="eyebrow">LOCAL CODING WORKSPACE</p>
      <h1>Pick up where you left off.</h1>
      <p className="quiet">
        Create or open a session to work with an agent in an isolated workspace.
      </p>
    </div>
  )
}
