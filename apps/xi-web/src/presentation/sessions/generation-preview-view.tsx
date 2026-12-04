import type { GenerationPreview } from '@/domain/run'

export function GenerationPreviewView({ preview }: { preview: GenerationPreview }) {
  if (preview.kind === 'reasoning')
    return (
      <div className="generation-preview reasoning-preview">
        <span className="quiet">Reasoning</span>
        <div>{preview.text}</div>
      </div>
    )

  return (
    <div className="generation-preview">
      {preview.toolName && <span className="quiet">Preparing {preview.toolName}</span>}
      {preview.toolName ? <pre>{preview.text}</pre> : <div>{preview.text}</div>}
    </div>
  )
}
