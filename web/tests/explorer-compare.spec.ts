import { expect, test } from '@playwright/test'
import { compareCharacters } from '../src/explorer/characterDiff'

const marked = (values: string[]) =>
  compareCharacters(values).map((runs) => {
    return runs.filter((run) => run.changed).map((run) => run.text)
  })

test('aligns insertions, deletions and separated edits against the leftmost record', () => {
  expect(marked(['PUMP-101A', 'PUMP-102A', 'PUMP-101A'])).toEqual([['1'], ['2'], []])
  expect(marked(['48', '48000'])).toEqual([[], ['000']])
  expect(marked(['48000', '48'])).toEqual([['000'], []])
  expect(marked(['AB12CD34', 'ABX12CYD34'])).toEqual([[], ['X', 'Y']])
  expect(marked(['ABCDE', 'ABDE', 'ABCD', 'ABCDE'])).toEqual([['C', 'E'], [], [], []])
  expect(marked(['A B', 'AB', 'A  B'])).toEqual([[' '], [], [' ']])
  expect(marked(['', ''])).toEqual([[], []])
  expect(marked(['', 'bar', ''])).toEqual([[], ['bar'], []])
})

test('compares displayed graphemes while retaining the exact text of every record', () => {
  const values = ['Ölçü 👩‍🔧 İ1', 'Ölçü 👨‍🔧 I\u03072']
  expect(marked(values)).toEqual([
    ['👩‍🔧', '1'],
    ['👨‍🔧', '2'],
  ])
  expect(compareCharacters(values).map((runs) => runs.map((run) => run.text).join(''))).toEqual(values)
})
