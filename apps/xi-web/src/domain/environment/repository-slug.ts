// Accept an owner/name pair or its GitHub HTTPS clone URL.
const githubUrl = /^https:\/\/github\.com\/(.*)$/i
const repositoryPart = /^[a-z0-9_.][a-z0-9_.-]*$/
const reservedParts = new Set(['.', '..', '.git'])

export function repositorySlug(value: string): string | null {
  const input = value.trim()
  const url = githubUrl.exec(input)
  const name = url ? url[1].replace(/^\/+|\/+$/g, '') : input
  const slug = name.replace(/\.git$/, '').toLowerCase()
  const parts = slug.split('/')
  return parts.length === 2 &&
    parts.every((part) => repositoryPart.test(part) && !reservedParts.has(part))
    ? slug
    : null
}
