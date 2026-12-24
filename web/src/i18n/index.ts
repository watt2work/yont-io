import { administrationEnglish } from '../administration/messages'
import { artifactEnglish } from '../artifacts/messages'
import { atlasEnglish } from '../atlas/messages'
import { feedbackEnglish } from '../feedback/messages'
import { language } from '../preferences'
import { trialEnglish } from './editionMessages'
import { equipmentEnglish } from './editionMessages'
import { plantEnglish } from './editionMessages'
import { english } from './messages'
import { explorerEnglish } from '../explorer/messages'
import { apiEnglish } from './apiMessages'
import { dataportEnglish } from '../dataport/messages'
import { loginEnglish } from '../login/messages'
import { deepConsoleEnglish } from '../deepconsole/messages'
import { shellEnglish } from '../shell/messages'

import { visionEnglish } from '../vision/messages'

// The storage and solar plant twins come first so the portal's own wording wins where both translate the same text.
const translations = { ...trialEnglish, ...shellEnglish, ...loginEnglish, ...deepConsoleEnglish, ...equipmentEnglish, ...artifactEnglish, ...atlasEnglish, ...visionEnglish, ...english, ...apiEnglish, ...explorerEnglish, ...dataportEnglish, ...feedbackEnglish, ...administrationEnglish, ...plantEnglish }

type Values = Record<string, string | number>
export type Message = { key: string; values: Values }

// Store the key and its arguments for notices that may outlive a language switch.
export const message = (key: string, values: Values): Message => ({ key, values })

export const hasTranslation = (key: string) => Object.hasOwn(translations, key)

export function t(source: string | Message | undefined | null, values?: Values): string {
  if (!source) return ''
  const key = typeof source === 'string' ? source : source.key
  const params = typeof source === 'string' ? values : source.values
  const text = language.value === 'en' && hasTranslation(key) ? translations[key] : key
  return params ? text.replace(/\{(\w+)\}/g, (match, name) => Object.hasOwn(params, name) ? String(params[name]) : match) : text
}
