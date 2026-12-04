// Only these characters have stable case-insensitive equivalents in the archive inventory.
const indexedCharacters = /[a-z0-9\u3041-\u3096\u30a1-\u30fa\u3400-\u4dbf\u4e00-\u9fff]/g
// The history API prefixes a hexadecimal 960-bit membership filter with "~".
const bucketCount = 960
const maxHexDigits = bucketCount / 4
const hexDigits = /^[0-9a-f]+$/

export function createCharacterFilter(query: string) {
  const required = [...new Set(query.toLowerCase().match(indexedCharacters))]
  const mask = required.reduce(
    (bits, c) => bits | (1n << BigInt(c.codePointAt(0)! % bucketCount)),
    0n,
  )
  return {
    canFilter: required.length > 0,
    mayMatch(characters?: string | null) {
      if (characters == null || !required.length) return true
      if (!characters.startsWith('~')) return required.every((char) => characters.includes(char))
      const hex = characters.slice(1)
      if (hex.length > maxHexDigits || !hexDigits.test(hex)) return true
      return (BigInt('0x' + hex) & mask) === mask
    },
  }
}
