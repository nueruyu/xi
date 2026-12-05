import { expect, test } from 'vitest'
import { parseGitPatch } from '../../src/ui/content/git-patch.js'

test('keeps rename-only and modified files in one patch without losing source', () => {
  const rename = [
    'diff --git a/old name.txt b/new name.txt',
    'similarity index 100%',
    'rename from old name.txt',
    'rename to new name.txt',
    '',
  ].join('\n')
  const edit = [
    String.raw`diff --git "a/\303\251.txt" "b/\303\251.txt"`,
    String.raw`--- "a/\303\251.txt"`,
    String.raw`+++ "b/\303\251.txt"`,
    '@@ -1 +1,2 @@',
    '-old',
    '+new',
    '+second',
    '',
  ].join('\n')

  expect(
    parseGitPatch(rename + edit).map(({ path, added, removed, patch }) => ({
      path,
      added,
      removed,
      patch,
    })),
  ).toEqual([
    { path: 'new name.txt', added: 0, removed: 0, patch: rename },
    { path: '\u00e9.txt', added: 2, removed: 1, patch: edit },
  ])
})

test('uses the old path for deletes and the header for binary files', () => {
  const patch = [
    'diff --git a/deleted.txt b/deleted.txt',
    '--- a/deleted.txt',
    '+++ /dev/null',
    '@@ -1 +0,0 @@',
    '-removed',
    'diff --git a/image.png b/image.png',
    'Binary files a/image.png and b/image.png differ',
    '',
  ].join('\n')
  expect(parseGitPatch(patch).map((file) => [file.path, file.removed])).toEqual([
    ['deleted.txt', 1],
    ['image.png', 0],
  ])
})
