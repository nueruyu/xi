export function createSerializedSizeEstimator() {
  const encoder = new TextEncoder()
  const weights = new WeakMap<object, number>()
  return (value: object) => {
    const known = weights.get(value)
    if (known !== undefined) return known
    const size = encoder.encode(JSON.stringify(value)).byteLength
    weights.set(value, size)
    return size
  }
}
