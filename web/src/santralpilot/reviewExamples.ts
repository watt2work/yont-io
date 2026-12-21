import { t } from '../i18n'
import samples from './reviewSamples.json'

export const maintenanceStates = ['Teyit bekliyor', 'Zamanında döndü', 'Gecikti'] as const
export type CaseKind = keyof typeof samples

// The preview worker reads the same raw examples. The last column of each
// training row is a class index. The evidence packets contain no target label.
interface ReviewSet {
  source: string
  labels: string[]
  rows: number[][]
  inputs: Record<string, number[]>
  compare: Record<string, string>
}
export const reviewSets: Record<CaseKind, ReviewSet> = samples

export function describeReading(kind: CaseKind, [a, b, c]: number[]) {
  if (kind === 'well') {
    return t('Fark {gap} t/h · Not gecikmesi {lag} dk · 30 dk değişimi −{change} t/h', { gap: a, lag: b, change: c })
  }
  if (kind === 'basin') {
    return t('{state} · Su {water} · Debi kaydı {age} dk önce', {
      state: t(maintenanceStates[a]), water: b ? t('uygun') : t('yetersiz'), age: c,
    })
  }
  return a === 0 ? t('Yalnızca harita · Saha kaydı yok') :
    t('{notes} saha notu · {obstacles} engel · {width}', {
      notes: a, obstacles: b, width: c ? t('Genişlik ölçüldü') : t('Genişlik bilinmiyor'),
    })
}
