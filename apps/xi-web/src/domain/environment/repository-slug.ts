export function repositorySlug(value: string): string | null {
  const input = value.trim()
  const route = /^https:\/\/github\.com\/(.*)$/i.exec(input)
  const name = route ? route[1].replace(/^\/+|\/+$/g, '') : input
  const slug = name.replace(/\.git$/, '').toLowerCase()
  return /^[a-z0-9_.][a-z0-9_.-]*\/[a-z0-9_.][a-z0-9_.-]*$/.test(slug) &&
    slug.split('/').every((part) => !['.', '..', '.git'].includes(part))
    ? slug
    : null
}
