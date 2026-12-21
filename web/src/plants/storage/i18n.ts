import { storageEnglish } from './messages'

// The twin is written in Turkish and translated by the portal's dictionary (storageEnglish in ./messages);
// the language is the portal's own choice.
export { t } from '../../i18n'
export { language } from '../../preferences'
export type Language = 'tr' | 'en'

/** A text in the language given, whatever the page shows: for files written in both languages (the case reports). */
export function translate(lang: Language, text: string, params: Record<string, string | number> = {}) {
  const base = lang === 'en' ? (storageEnglish[text] ?? text) : text
  return base.replace(/\{(\w+)\}/g, (all, key: string) => (key in params ? String(params[key]) : all))
}
