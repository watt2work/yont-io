import { diffArrays } from 'diff'

export type CharacterRun = { text: string; changed: boolean }

const segmenter = typeof Intl.Segmenter === 'function' ? new Intl.Segmenter() : undefined
const characters = (value: string) =>
  segmenter ? Array.from(segmenter.segment(value), (part) => part.segment) : Array.from(value)
const plain = (value: string): CharacterRun[] => (value ? [{ text: value, changed: false }] : [])

function runs(chars: string[], changed: Uint8Array): CharacterRun[] {
  const result: CharacterRun[] = []
  for (let start = 0; start < chars.length; ) {
    let end = start + 1
    while (end < chars.length && changed[start] === changed[end]) end++
    result.push({ text: chars.slice(start, end).join(''), changed: Boolean(changed[start]) })
    start = end
  }
  return result
}

/** Each column retains its original text. The baseline marks the union of deletions across comparisons. */
export function compareCharacters(values: string[]): CharacterRun[][] {
  const [baseline, ...others] = values
  if (others.every((value) => value === baseline)) return values.map(plain)

  const base = characters(baseline)
  const baseKeys = base.map((char) => char.normalize('NFC'))
  const baseChanges = new Uint8Array(base.length)
  const compared = others.map((value) => {
    if (value === baseline) return plain(value)
    const chars = characters(value)
    const keys = chars.map((char) => char.normalize('NFC'))
    const changes = new Uint8Array(chars.length)
    let basePosition = 0,
      position = 0

    for (const part of diffArrays(baseKeys, keys)) {
      if (part.removed) {
        baseChanges.fill(1, basePosition, basePosition + part.count)
      } else if (part.added) {
        changes.fill(1, position, position + part.count)
      }
      if (!part.added) basePosition += part.count
      if (!part.removed) position += part.count
    }
    return runs(chars, changes)
  })
  return [runs(base, baseChanges), ...compared]
}
