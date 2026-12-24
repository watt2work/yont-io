import type { Language } from '../../preferences'

export type Text = Record<Language, string>
export const both = (tr: string, en: string): Text => ({ tr, en })

// Two fictional snapshots. Neither column represents a limit or an operating target.
export function reading(tr: string, en: string, unit: string, reference: number, sample: number) {
  return { label: both(tr, en), unit, reference, sample }
}

type Reading = ReturnType<typeof reading>
export type Scenario = {
  key: string
  title: Text
  readings: [Reading, Reading]
  question: Text
  check: Text
}
