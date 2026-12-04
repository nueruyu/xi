function gitPath(value: string) {
  let path = value.split('\t')[0]
  if (path.startsWith('"') && path.endsWith('"')) {
    const escaped: Record<string, string> = {
      t: '\t',
      n: '\n',
      r: '\r',
      b: '\b',
      f: '\f',
      v: '\v',
      a: '\x07',
    }
    path = path.slice(1, -1).replace(/(?:\\[0-7]{3})+|\\(.)/g, (chunk: string, char?: string) => {
      if (char !== undefined) return escaped[char] ?? char
      const bytes = chunk
        .split('\\')
        .slice(1)
        .map((octal) => parseInt(octal, 8))
      return new TextDecoder().decode(Uint8Array.from(bytes))
    })
  }
  return path
}

export function parseGitPatch(patch: string) {
  const files = patch.trimEnd() ? patch.split(/^(?=diff --git )/m) : []
  return files.map((block) => {
    const lines = block.split('\n')
    if (lines.at(-1) === '') lines.pop()
    const hunk = lines.findIndex((line) => line.startsWith('@@'))
    const headers = hunk < 0 ? lines : lines.slice(0, hunk)
    const headerPath = (prefix: string) => {
      const raw = headers.find((line) => line.startsWith(prefix))?.slice(prefix.length)
      return raw && raw !== '/dev/null' ? gitPath(raw).replace(/^[ab]\//, '') : undefined
    }
    const rename = headers.find(
      (line) => line.startsWith('rename to ') || line.startsWith('copy to '),
    )
    const names = lines[0].match(
      /^diff --git (?:"(?:\\.|[^"\\])*"|a\/.*?) ("(?:\\.|[^"\\])*"|b\/.*)$/,
    )
    const path =
      headerPath('+++ ') ??
      headerPath('--- ') ??
      (rename && gitPath(rename.slice(rename.indexOf(' to ') + 4))) ??
      (names && gitPath(names[1]).replace(/^b\//, '')) ??
      'Patch'
    let added = 0,
      removed = 0
    if (hunk >= 0)
      for (let i = hunk + 1; i < lines.length; i++) {
        if (lines[i].startsWith('+')) added++
        else if (lines[i].startsWith('-')) removed++
      }
    return { path, lines, hunk, added, removed, patch: block }
  })
}

export function patchLineKind(line: string, index: number, hunk: number) {
  if (line.startsWith('@@')) return 'hunk'
  if (hunk < 0 || index < hunk) return 'meta'
  if (line.startsWith('+')) return 'add'
  if (line.startsWith('-')) return 'remove'
  return 'context'
}
