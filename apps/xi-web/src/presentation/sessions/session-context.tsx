import { Layers2 } from 'lucide-react'

export function SessionContext({
  environment,
  repositories,
}: {
  environment: string
  repositories: readonly string[]
}) {
  return (
    <details className="session-context">
      <summary>
        <Layers2 size={14} /> <span className="context-name">{environment}</span>
        <span className="context-count">
          {repositories.length} {repositories.length === 1 ? 'repo' : 'repos'}
        </span>
      </summary>
      <div>
        <strong>{environment}</strong>
        {repositories.map((repo) => (
          <code key={repo}>{repo}</code>
        ))}
      </div>
    </details>
  )
}
