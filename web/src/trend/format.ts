import { language } from '../preferences'
import { utc } from '../api'
import { iso } from './model'

export const tr = (en: string, turkish: string) => (language.value === 'en' ? en : turkish)
export const timeLabel = (t: number, date = true) => utc(iso(t), date)
