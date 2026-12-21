import { language } from './i18n'

// Numbers in the reader's language: decimal comma in Turkish, an em dash for a missing value.
export function number(value: number | null | undefined, digits = 1) {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—'
  return value.toLocaleString(language.value === 'tr' ? 'tr-TR' : 'en-GB', { minimumFractionDigits: digits, maximumFractionDigits: digits })
}
/** Capacity in kWp, or MWp from 10 000 kWp up. */
export const kwp = (value: number, digits = 1) => (Math.abs(value) >= 10_000 ? `${number(value / 1000, digits)} MWp` : `${number(value, value < 100 ? digits : 0)} kWp`)
/** AC power, kW. */
export const kw = (value: number) => `${number(value, 0)} kW`
/** Energy, kWh below a MWh and MWh above it. */
export const energy = (kwh: number) => (Math.abs(kwh) >= 1000 ? `${number(kwh / 1000, 1)} MWh` : `${number(kwh, 0)} kWh`)
/** Local solar hours as a clock time: 13.5 is 13:30. */
export const clock = (hours: number) => {
  const minutes = Math.round(hours * 60)
  return `${String(Math.floor(minutes / 60) % 24).padStart(2, '0')}:${String(minutes % 60).padStart(2, '0')}`
}
export const percent =(share: number, digits = 1) => `%${number(share * 100, digits)}`
