import { type Language, language } from './i18n'

// Numbers in the reader's language: decimal comma in Turkish, an em dash for a missing value.
export function number(value: number | null | undefined, digits = 1, lang: Language = language.value) {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—'
  return value.toLocaleString(lang === 'tr' ? 'tr-TR' : 'en-GB', { minimumFractionDigits: digits, maximumFractionDigits: digits })
}
/** Power with its unit: kW under a megawatt, so a cabinet reads 100 kW and a plant 7,5 MW. */
export const power = (mw: number | null | undefined, digits = 1) =>
  mw !== null && mw !== undefined && Math.abs(mw) < 1 ? `${number(mw * 1000, 0)} kW` : `${number(mw, digits)} MW`
/** Energy with its unit: kWh under a megawatt-hour. */
export const energy = (mwh: number | null | undefined, digits = 1) =>
  mwh !== null && mwh !== undefined && Math.abs(mwh) < 1 ? `${number(mwh * 1000, 0)} kWh` : `${number(mwh, digits)} MWh`
