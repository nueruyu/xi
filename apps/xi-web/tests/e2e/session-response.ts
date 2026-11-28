export function sessionResponse(
  title: string,
  options: { repositories?: string[]; created_at?: string } = {},
) {
  return {
    id: 's',
    environment_id: 'e',
    environment_name: 'Lab',
    repositories: options.repositories ?? [],
    title,
    created_at: options.created_at ?? 'today',
    deleting: false,
  }
}
