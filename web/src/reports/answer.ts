import { statistics, type Result } from '../dataport/model'

export function answerQuestion(question: string, result: Result | undefined, tr: boolean): string {
  if (!result?.series.length) return tr ? 'Önce bir ölçüm seçip raporu yükleyin.' : 'Select a measurement and load the report first.'
  const words = question.toLocaleLowerCase(tr ? 'tr-TR' : 'en-GB')
  const selected = result.series.find(item => words.includes(item.tag.name.toLocaleLowerCase(tr ? 'tr-TR' : 'en-GB'))) ?? result.series[0]
  const stat = statistics([selected])[0]
  if (!stat || !stat.valid) return tr ? 'Seçilen dönemde iyi kaliteli sayısal ölçüm yok.' : 'There are no good numeric readings in the selected period.'
  const format = (value: number | null) => value == null ? '—' : new Intl.NumberFormat(tr ? 'tr-TR' : 'en-GB', { maximumFractionDigits: 2 }).format(value)
  const metric = /en yüksek|maksimum|max|highest|peak/.test(words) ? 'max'
    : /en düşük|minimum|min|lowest/.test(words) ? 'min'
      : /son|güncel|latest|last|current/.test(words) ? 'latest' : 'mean'
  const latest = [...selected.rows].reverse().find(row => row.quality.toLowerCase() === 'good' && row.value != null && Number.isFinite(row.value))
  const value = metric === 'latest' ? latest?.value ?? null : stat[metric]
  const label = tr ? { max: 'en yüksek', min: 'en düşük', latest: 'son iyi kaliteli', mean: 'ortalama' }[metric]
    : { max: 'maximum', min: 'minimum', latest: 'latest good', mean: 'average' }[metric]
  return tr
    ? `${selected.tag.plant} · ${selected.tag.name} için ${label} değer ${format(value)} ${stat.unit}. ${stat.valid} iyi kaliteli kayıt kullanıldı.`
    : `For ${selected.tag.plant} · ${selected.tag.name}, the ${label} value is ${format(value)} ${stat.unit}. Based on ${stat.valid} good readings.`
}
